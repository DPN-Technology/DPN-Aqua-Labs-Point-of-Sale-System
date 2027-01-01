#pragma once

// Copy this file to dpn_config.h and fill in the values for ONE tank controller.
// Do not commit real Wi-Fi/MQTT passwords to source control.
#define DPN_WIFI_SSID              "YOUR_WIFI_SSID"
#define DPN_WIFI_PASSWORD          "YOUR_WIFI_PASSWORD"
#define DPN_MQTT_HOST              "192.168.1.10"
#define DPN_MQTT_PORT              1883
#define DPN_MQTT_USERNAME          "aquanode"
#define DPN_MQTT_PASSWORD          "CHANGE_ME"
#define DPN_MQTT_TLS               0

#define DPN_CONTROLLER_ID          "AQUANODE-TANK-001"
#define DPN_CONTROLLER_NAME        "AquaNode Tank 001"
#define DPN_TANK_NAME              "Tank 1"
#define DPN_FIRMWARE_VERSION       "1.0.0"

// Classic ESP32 DevKit V1 reference pin map.
#define DPN_PIN_ONEWIRE_TEMP       4
#define DPN_PIN_WATER_LEVEL        34
#define DPN_PIN_FLOW               27
#define DPN_PIN_LEAK               26
#define DPN_PIN_LOCAL_ALARM        25
#define DPN_I2C_SDA                21
#define DPN_I2C_SCL                22

// Atlas Scientific EZO default I2C addresses.
#define DPN_EZO_DO_ADDR            0x61
#define DPN_EZO_ORP_ADDR           0x62
#define DPN_EZO_PH_ADDR            0x63
#define DPN_EZO_EC_ADDR            0x64

#define DPN_ENABLE_TEMPERATURE     1
#define DPN_ENABLE_PH              1
#define DPN_ENABLE_ORP             1
#define DPN_ENABLE_EC_TDS          1
#define DPN_ENABLE_DO              1
#define DPN_ENABLE_WATER_LEVEL     1
#define DPN_ENABLE_LEAK            1
#define DPN_ENABLE_FLOW            1

// Water-level calibration: ADC value at the real EMPTY and FULL points.
// 0/4095 maps the whole ADC range and MUST be calibrated for the installed sensor.
#define DPN_LEVEL_RAW_EMPTY        0
#define DPN_LEVEL_RAW_FULL         4095

// Flow calibration. Set to the measured pulses per US gallon for your flow sensor.
// A value <=0 leaves flow unavailable rather than inventing a reading.
#define DPN_FLOW_PULSES_PER_GALLON 0.0f

#define DPN_SAMPLE_INTERVAL_MS     10000UL
#define DPN_MQTT_KEEPALIVE_SEC     30
#define DPN_LOCAL_ALARM_ACTIVE_HIGH 1
