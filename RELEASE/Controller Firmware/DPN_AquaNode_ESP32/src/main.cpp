#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <Wire.h>
#include <Preferences.h>
#include "dpn_config.h"

static const char* STATUS_ONLINE = "online";
static const char* STATUS_OFFLINE = "offline";

OneWire oneWire(DPN_PIN_ONEWIRE_TEMP);
DallasTemperature tempBus(&oneWire);
WiFiClient plainClient;
WiFiClientSecure secureClient;
PubSubClient mqtt(DPN_MQTT_TLS ? static_cast<Client&>(secureClient) : static_cast<Client&>(plainClient));
Preferences prefs;

volatile uint32_t flowPulses = 0;
portMUX_TYPE flowMux = portMUX_INITIALIZER_UNLOCKED;
uint32_t lastSampleMs = 0;
uint32_t lastFlowMs = 0;
uint32_t lastFlowPulses = 0;
uint32_t sequenceNo = 0;
float flowTotalGallons = 0.0f;
uint32_t lastPersistMs = 0;
bool forceSample = false;

String telemetryTopic;
String commandTopic;
String statusTopic;

void IRAM_ATTR flowISR() {
  portENTER_CRITICAL_ISR(&flowMux);
  flowPulses++;
  portEXIT_CRITICAL_ISR(&flowMux);
}

String slugify(const String &src) {
  String out;
  for (size_t i=0; i<src.length(); ++i) {
    char c=src[i];
    if (isalnum(static_cast<unsigned char>(c))) out += static_cast<char>(tolower(c));
    else if (c==' ' || c=='_' || c=='-') out += '-';
  }
  while (out.indexOf("--") >= 0) out.replace("--", "-");
  if (!out.length()) out="tank";
  return out;
}

void localAlarm(bool active) {
#if DPN_LOCAL_ALARM_ACTIVE_HIGH
  digitalWrite(DPN_PIN_LOCAL_ALARM, active ? HIGH : LOW);
#else
  digitalWrite(DPN_PIN_LOCAL_ALARM, active ? LOW : HIGH);
#endif
}

bool ezoCommand(uint8_t address, const String &command) {
  Wire.beginTransmission(address);
  Wire.write(reinterpret_cast<const uint8_t*>(command.c_str()), command.length());
  return Wire.endTransmission() == 0;
}

bool ezoRead(uint8_t address, String &response, uint16_t waitMs) {
  if (!ezoCommand(address, "R")) return false;
  delay(waitMs);
  Wire.requestFrom(static_cast<int>(address), 32);
  if (!Wire.available()) return false;
  uint8_t code=Wire.read();
  if (code != 1) {
    while (Wire.available()) Wire.read();
    return false;
  }
  response="";
  while (Wire.available()) {
    char c=static_cast<char>(Wire.read());
    if (c==0) break;
    response += c;
  }
  response.trim();
  return response.length() > 0;
}

bool parseFloat(const String &s, float &out) {
  char *end=nullptr;
  float v=strtof(s.c_str(), &end);
  if (end==s.c_str() || !isfinite(v)) return false;
  out=v; return true;
}

int splitCsv(const String &s, float *out, int maxCount) {
  int count=0, start=0;
  while (count < maxCount && start <= static_cast<int>(s.length())) {
    int comma=s.indexOf(',', start);
    String part = comma < 0 ? s.substring(start) : s.substring(start, comma);
    float v;
    if (!parseFloat(part, v)) break;
    out[count++]=v;
    if (comma < 0) break;
    start=comma+1;
  }
  return count;
}

float readTemperatureF(bool &ok, float &tempC) {
  ok=false; tempC=NAN;
#if DPN_ENABLE_TEMPERATURE
  tempBus.requestTemperatures();
  float c=tempBus.getTempCByIndex(0);
  if (c > -100.0f && c < 125.0f && isfinite(c)) {
    ok=true; tempC=c; return c*9.0f/5.0f+32.0f;
  }
#endif
  return NAN;
}

float readWaterLevel(bool &ok) {
  ok=false;
#if DPN_ENABLE_WATER_LEVEL
  uint32_t total=0;
  for (int i=0;i<16;i++) { total += analogRead(DPN_PIN_WATER_LEVEL); delay(3); }
  float raw=total/16.0f;
  float denom=static_cast<float>(DPN_LEVEL_RAW_FULL-DPN_LEVEL_RAW_EMPTY);
  if (fabsf(denom) < 1.0f) return NAN;
  float pct=(raw-DPN_LEVEL_RAW_EMPTY)*100.0f/denom;
  pct=constrain(pct,0.0f,100.0f); ok=true; return pct;
#else
  return NAN;
#endif
}

bool readLeak() {
#if DPN_ENABLE_LEAK
  // Reference wiring uses a dry contact / open-collector sensor to GND.
  return digitalRead(DPN_PIN_LEAK) == LOW;
#else
  return false;
#endif
}

float readFlowGPH(bool &ok) {
  ok=false;
#if DPN_ENABLE_FLOW
  uint32_t now=millis();
  uint32_t pulses;
  portENTER_CRITICAL(&flowMux); pulses=flowPulses; portEXIT_CRITICAL(&flowMux);
  uint32_t elapsed=now-lastFlowMs;
  uint32_t delta=pulses-lastFlowPulses;
  lastFlowMs=now; lastFlowPulses=pulses;
  if (DPN_FLOW_PULSES_PER_GALLON <= 0.0f || elapsed==0) return NAN;
  float gallons=static_cast<float>(delta)/DPN_FLOW_PULSES_PER_GALLON;
  flowTotalGallons += gallons;
  ok=true;
  return gallons * 3600000.0f / static_cast<float>(elapsed);
#else
  return NAN;
#endif
}

void configureEzoOutputs() {
#if DPN_ENABLE_EC_TDS
  ezoCommand(DPN_EZO_EC_ADDR,"O,EC,1"); delay(300);
  ezoCommand(DPN_EZO_EC_ADDR,"O,TDS,1"); delay(300);
  ezoCommand(DPN_EZO_EC_ADDR,"O,S,1"); delay(300);
  ezoCommand(DPN_EZO_EC_ADDR,"O,SG,1"); delay(300);
#endif
#if DPN_ENABLE_DO
  ezoCommand(DPN_EZO_DO_ADDR,"O,%,1"); delay(300);
#endif
}

void compensateEzo(float tempC, float salinityPsu) {
  if (!isfinite(tempC)) return;
  String t="T,"+String(tempC,2);
#if DPN_ENABLE_PH
  ezoCommand(DPN_EZO_PH_ADDR,t);
#endif
#if DPN_ENABLE_EC_TDS
  ezoCommand(DPN_EZO_EC_ADDR,t);
#endif
#if DPN_ENABLE_DO
  ezoCommand(DPN_EZO_DO_ADDR,t);
  if (isfinite(salinityPsu)) ezoCommand(DPN_EZO_DO_ADDR,"S,"+String(salinityPsu,2));
#endif
}

void addHealth(JsonObject health, JsonArray faults, const char *key, bool ok, const char *faultText) {
  health[key]=ok ? "GOOD" : "FAULT";
  if (!ok && faultText && *faultText) faults.add(faultText);
}

void publishStatus(const char *status, bool retained=true) {
  if (!mqtt.connected()) return;
  JsonDocument doc;
  doc["controller_id"]=DPN_CONTROLLER_ID;
  doc["controller_name"]=DPN_CONTROLLER_NAME;
  doc["tank"]=DPN_TANK_NAME;
  doc["firmware_version"]=DPN_FIRMWARE_VERSION;
  doc["status"]=status;
  doc["ip_address"]=WiFi.localIP().toString();
  doc["mac_address"]=WiFi.macAddress();
  doc["rssi_dbm"]=WiFi.RSSI();
  String body; serializeJson(doc,body);
  mqtt.publish(statusTopic.c_str(),body.c_str(),retained);
}

void sampleAndPublish() {
  if (!mqtt.connected()) return;
  bool tempOk=false, levelOk=false, flowOk=false;
  float tempC=NAN;
  float tempF=readTemperatureF(tempOk,tempC);
  float waterLevel=readWaterLevel(levelOk);
  bool leak=readLeak();
  float flowGph=readFlowGPH(flowOk);

  float ph=NAN, orp=NAN, ec=NAN, tds=NAN, salPsu=NAN, sg=NAN, doMg=NAN, doPct=NAN;
  bool phOk=false, orpOk=false, ecOk=false, doOk=false;
  String resp;

  // Read EC before DO so salinity compensation can use the same sample.
#if DPN_ENABLE_EC_TDS
  if (ezoRead(DPN_EZO_EC_ADDR,resp,700)) {
    float vals[4]; int n=splitCsv(resp,vals,4);
    if (n>=1) { ec=vals[0]; ecOk=true; }
    if (n>=2) tds=vals[1];
    if (n>=3) salPsu=vals[2];
    if (n>=4) sg=vals[3];
  }
#endif
  compensateEzo(tempC,salPsu);

#if DPN_ENABLE_PH
  if (ezoRead(DPN_EZO_PH_ADDR,resp,950)) phOk=parseFloat(resp,ph);
#endif
#if DPN_ENABLE_ORP
  if (ezoRead(DPN_EZO_ORP_ADDR,resp,950)) orpOk=parseFloat(resp,orp);
#endif
#if DPN_ENABLE_DO
  if (ezoRead(DPN_EZO_DO_ADDR,resp,700)) {
    float vals[2]; int n=splitCsv(resp,vals,2);
    if (n>=1) { doMg=vals[0]; doOk=true; }
    if (n>=2) doPct=vals[1];
  }
#endif

  JsonDocument doc;
  doc["schema"]="dpn.aquanode.telemetry.v1";
  doc["controller_id"]=DPN_CONTROLLER_ID;
  doc["controller_name"]=DPN_CONTROLLER_NAME;
  doc["tank"]=DPN_TANK_NAME;
  doc["firmware_version"]=DPN_FIRMWARE_VERSION;
  doc["sequence"]=++sequenceNo;
  doc["uptime_s"]=millis()/1000UL;
  doc["ip_address"]=WiFi.localIP().toString();
  doc["mac_address"]=WiFi.macAddress();
  doc["rssi_dbm"]=WiFi.RSSI();
  doc["leak_detected"]=leak;

  JsonArray capabilities=doc["capabilities"].to<JsonArray>();
#if DPN_ENABLE_TEMPERATURE
  capabilities.add("temperature"); if (tempOk) doc["temperature"]=tempF;
#endif
#if DPN_ENABLE_PH
  capabilities.add("ph"); if (phOk) doc["ph"]=ph;
#endif
#if DPN_ENABLE_WATER_LEVEL
  capabilities.add("water_level"); if (levelOk) doc["water_level"]=waterLevel;
#endif
#if DPN_ENABLE_LEAK
  capabilities.add("leak_detected");
#endif
#if DPN_ENABLE_ORP
  capabilities.add("orp_mv"); if (orpOk) doc["orp_mv"]=orp;
#endif
#if DPN_ENABLE_EC_TDS
  capabilities.add("ec_us_cm"); capabilities.add("tds_ppm"); capabilities.add("salinity_psu"); capabilities.add("salinity");
  if (ecOk) doc["ec_us_cm"]=ec;
  if (isfinite(tds)) doc["tds_ppm"]=tds;
  if (isfinite(salPsu)) doc["salinity_psu"]=salPsu;
  if (isfinite(sg)) doc["salinity"]=sg;
#endif
#if DPN_ENABLE_DO
  capabilities.add("dissolved_oxygen_mg_l"); capabilities.add("dissolved_oxygen_percent");
  if (doOk) doc["dissolved_oxygen_mg_l"]=doMg;
  if (isfinite(doPct)) doc["dissolved_oxygen_percent"]=doPct;
#endif
#if DPN_ENABLE_FLOW
  capabilities.add("flow_rate_gph"); capabilities.add("flow_total_gallons");
  if (flowOk) { doc["flow_rate_gph"]=flowGph; doc["flow_total_gallons"]=flowTotalGallons; }
#endif

  JsonObject health=doc["sensor_health"].to<JsonObject>();
  JsonArray faults=doc["sensor_faults"].to<JsonArray>();
#if DPN_ENABLE_TEMPERATURE
  addHealth(health,faults,"temperature",tempOk,"temperature_probe");
#endif
#if DPN_ENABLE_PH
  addHealth(health,faults,"ph",phOk,"ph_probe_or_ezo");
#endif
#if DPN_ENABLE_WATER_LEVEL
  addHealth(health,faults,"water_level",levelOk,"water_level_input");
#endif
#if DPN_ENABLE_LEAK
  health["leak_sensor"]="GOOD";
#endif
#if DPN_ENABLE_ORP
  addHealth(health,faults,"orp_mv",orpOk,"orp_probe_or_ezo");
#endif
#if DPN_ENABLE_EC_TDS
  addHealth(health,faults,"ec_us_cm",ecOk,"ec_probe_or_ezo");
#endif
#if DPN_ENABLE_DO
  addHealth(health,faults,"dissolved_oxygen_mg_l",doOk,"do_probe_or_ezo");
#endif
#if DPN_ENABLE_FLOW
  if (DPN_FLOW_PULSES_PER_GALLON <= 0.0f) health["flow_rate_gph"]="NOT_CONFIGURED";
  else addHealth(health,faults,"flow_rate_gph",flowOk,"flow_input_fault");
#endif

  localAlarm(leak || faults.size()>0);
  String payload; serializeJson(doc,payload);
  bool published=mqtt.publish(telemetryTopic.c_str(),payload.c_str(),false);
  Serial.printf("Telemetry %s (%u bytes)\n", published?"published":"FAILED", payload.length());

  if (millis()-lastPersistMs > 60000UL) {
    lastPersistMs=millis(); prefs.putFloat("flowTotal",flowTotalGallons);
  }
}

void handleCommand(char* topic, byte* payload, unsigned int length) {
  JsonDocument doc;
  DeserializationError err=deserializeJson(doc,payload,length);
  if (err) return;
  String command=doc["command"] | "";
  command.toLowerCase();
  if (command=="reboot") { delay(250); ESP.restart(); }
  if (command=="sample_now") { forceSample=true; }
  if (command=="clear_local_alarm") { localAlarm(false); }

  String sensor=doc["sensor"] | "";
  String action=doc["action"] | "";
  float reference=doc["reference"] | NAN;
  sensor.toLowerCase(); action.toLowerCase();
  if (command=="calibrate" && sensor.length() && action.length()) {
    String c;
    uint8_t addr=0;
    if (sensor=="ph") {
      addr=DPN_EZO_PH_ADDR;
      if (action=="clear") c="Cal,clear";
      else if (action=="mid") c="Cal,mid,"+String(reference,3);
      else if (action=="low") c="Cal,low,"+String(reference,3);
      else if (action=="high") c="Cal,high,"+String(reference,3);
    } else if (sensor=="orp") {
      addr=DPN_EZO_ORP_ADDR;
      if (action=="clear") c="Cal,clear";
      else if (action=="point") c="Cal,"+String(reference,1);
    } else if (sensor=="ec") {
      addr=DPN_EZO_EC_ADDR;
      if (action=="clear") c="Cal,clear";
      else if (action=="dry") c="Cal,dry";
      else if (action=="low") c="Cal,low,"+String(reference,0);
      else if (action=="high") c="Cal,high,"+String(reference,0);
    } else if (sensor=="do") {
      addr=DPN_EZO_DO_ADDR;
      if (action=="clear") c="Cal,clear";
      else if (action=="air") c="Cal";
      else if (action=="zero") c="Cal,0";
    }
    if (addr && c.length()) ezoCommand(addr,c);
  }
}

void ensureWiFi() {
  if (WiFi.status()==WL_CONNECTED) return;
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(DPN_WIFI_SSID,DPN_WIFI_PASSWORD);
  Serial.print("Connecting Wi-Fi");
  uint32_t start=millis();
  while (WiFi.status()!=WL_CONNECTED && millis()-start<20000UL) { delay(300); Serial.print('.'); }
  Serial.println();
}

void ensureMqtt() {
  if (mqtt.connected() || WiFi.status()!=WL_CONNECTED) return;
  String clientId=String("DPN-")+DPN_CONTROLLER_ID+"-"+String((uint32_t)ESP.getEfuseMac(),HEX);
  mqtt.setServer(DPN_MQTT_HOST,DPN_MQTT_PORT);
  mqtt.setKeepAlive(DPN_MQTT_KEEPALIVE_SEC);
  mqtt.setCallback(handleCommand);
#if DPN_MQTT_TLS
  // Production TLS: install the broker CA with secureClient.setCACert(...)
  // before enabling DPN_MQTT_TLS. We intentionally do not use setInsecure().
#endif
  bool ok=mqtt.connect(clientId.c_str(),DPN_MQTT_USERNAME,DPN_MQTT_PASSWORD,statusTopic.c_str(),1,true,STATUS_OFFLINE);
  if (ok) {
    mqtt.subscribe(commandTopic.c_str(),1);
    publishStatus(STATUS_ONLINE,true);
  }
}

void setup() {
  Serial.begin(115200); delay(250);
  pinMode(DPN_PIN_LEAK,INPUT_PULLUP);
  pinMode(DPN_PIN_FLOW,INPUT_PULLUP);
  pinMode(DPN_PIN_LOCAL_ALARM,OUTPUT); localAlarm(false);
  analogReadResolution(12);
  Wire.begin(DPN_I2C_SDA,DPN_I2C_SCL);
  tempBus.begin();
  attachInterrupt(digitalPinToInterrupt(DPN_PIN_FLOW),flowISR,FALLING);
  prefs.begin("dpn-aquanode",false);
  flowTotalGallons=prefs.getFloat("flowTotal",0.0f);
  telemetryTopic="dpn/aqualabs/tanks/"+slugify(DPN_TANK_NAME)+"/telemetry";
  commandTopic="dpn/aqualabs/controllers/"+String(DPN_CONTROLLER_ID)+"/command";
  statusTopic="dpn/aqualabs/controllers/"+String(DPN_CONTROLLER_ID)+"/status";
  configureEzoOutputs();
  ensureWiFi(); ensureMqtt();
  lastFlowMs=millis(); lastSampleMs=millis()-DPN_SAMPLE_INTERVAL_MS;
  Serial.printf("DPN AquaNode %s -> %s\n",DPN_CONTROLLER_ID,telemetryTopic.c_str());
}

void loop() {
  ensureWiFi(); ensureMqtt();
  if (mqtt.connected()) mqtt.loop();
  uint32_t now=millis();
  if (forceSample || now-lastSampleMs>=DPN_SAMPLE_INTERVAL_MS) {
    forceSample=false; lastSampleMs=now; sampleAndPublish();
  }
  delay(10);
}
