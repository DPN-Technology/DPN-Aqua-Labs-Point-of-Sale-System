"""v2.12.0 — DPN AquaNode tank sensor-controller integration."""
from __future__ import annotations
from .versioning import window_title

import logging
import threading
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidgetItem,
    QTextEdit, QVBoxLayout, QWidget,
)

from .config import load as load_config
from .db import Alert, Audit, Device, SensorCalibration, SensorMeasurement, Session, Tank
from .hardware import MQTTGateway
from .secrets import load_mqtt_secret
from .sensor_telemetry import ingest_telemetry, ingest_controller_status, latest_metrics_for_tank
from .modern_ui import _dialog_shell

_LOG = logging.getLogger(__name__)
SENSOR_WILDCARD = "dpn/aqualabs/tanks/+/telemetry"
CONTROLLER_STATUS_WILDCARD = "dpn/aqualabs/controllers/+/status"


def _fmt(value, decimals=2, suffix=""):
    if value is None:
        return "—"
    try:
        text=f"{float(value):.{decimals}f}"
    except (TypeError, ValueError):
        return str(value)
    return f"{text}{suffix}"


def _metric(metrics, key):
    row=metrics.get(key)
    return row[0] if row else None


def _last_time(metrics):
    dates=[x[2] for x in metrics.values() if x and x[2]]
    return max(dates) if dates else None


def process_telemetry_v2120(self, tank_name, data, when, topic=""):
    payload=dict(data or {})
    if tank_name and not payload.get("tank"):
        payload["tank"]=tank_name
    result=ingest_telemetry(topic, payload, when)
    if not result.get("accepted"):
        _LOG.warning("AquaNode telemetry rejected: %s", result)
    return result


def _mqtt_status(self, online):
    self._v2120_mqtt_online=bool(online)


def _build_gateway(self):
    cfg=load_config(); m=cfg.get("mqtt",{})
    secret=load_mqtt_secret()
    def on_message(topic,data,when):
        if str(topic).endswith("/status"):
            ingest_controller_status(topic,data,when)
        else:
            self.process_telemetry(data.get("tank") or data.get("tank_name"),data,when,topic)
    gateway=MQTTGateway(on_message, lambda online:_mqtt_status(self,online))
    gateway.subscribe(SENSOR_WILDCARD, qos=1)
    gateway.subscribe(CONTROLLER_STATUS_WILDCARD, qos=1)
    with Session() as s:
        for d in s.query(Device).filter(Device.enabled==True).all():  # noqa: E712
            # Existing non-AquaNode device topics remain supported.
            if d.topic and d.device_type != "DPN AquaNode Controller":
                gateway.subscribe(d.topic, qos=1)
    gateway.connect(
        str(m.get("host") or "127.0.0.1"), int(m.get("port") or 1883),
        username=str(secret.get("username") or m.get("username") or "") or None,
        password=str(secret.get("password") or "") or None,
        tls=bool(m.get("tls",False)),
    )
    return gateway


def _connect_worker(self, notify=False):
    try:
        old=getattr(self,"mqtt",None)
        if old:
            try: old.close()
            except Exception as exc: _LOG.debug("Previous MQTT connection close failed", exc_info=exc)
        self.mqtt=_build_gateway(self)
        self._v2120_mqtt_error=""
        if notify:
            QTimer.singleShot(0, lambda: QMessageBox.information(self,"Tank Sensor Network",f"Connected to the MQTT sensor network.\n\nSubscribed to:\n{SENSOR_WILDCARD}"))
    except Exception as exc:
        self._v2120_mqtt_online=False
        self._v2120_mqtt_error=str(exc)
        _LOG.warning("Automatic AquaNode MQTT connection failed: %s",exc)
        if notify:
            QTimer.singleShot(0, lambda e=str(exc): QMessageBox.warning(self,"Tank Sensor Network",f"Could not connect to the configured MQTT broker.\n\n{e}\n\nUpdate MQTT settings under System Setup and try again."))


def connect_mqtt_dialog_v2120(self):
    threading.Thread(target=_connect_worker,args=(self,True),daemon=True,name="DPN-AquaNode-MQTT-Connect").start()


def auto_connect_mqtt_v2120(self):
    if getattr(self,"_v2120_auto_connect_started",False):
        return
    self._v2120_auto_connect_started=True
    threading.Thread(target=_connect_worker,args=(self,False),daemon=True,name="DPN-AquaNode-MQTT-Auto").start()


def tank_control_v2120(self):
    w,l=self.page_shell("DPN AquaNode Tank Sensor Command Center","Live chemistry, environmental and hydraulic telemetry from the tank microcontrollers")
    cards=QHBoxLayout()
    a,self.v2120_tank_count=self.stat_card("Monitored Tanks","0","Active tank systems",True);cards.addWidget(a)
    b,self.v2120_controller_count=self.stat_card("Controllers Online","0","AquaNode heartbeats");cards.addWidget(b)
    c,self.v2120_fault_count=self.stat_card("Sensor Faults","0","Probe/controller faults");cards.addWidget(c)
    d,self.v2120_critical_count=self.stat_card("Critical Alerts","0","Immediate attention");cards.addWidget(d)
    l.addLayout(cards)

    status=QFrame();status.setObjectName("card");sh=QHBoxLayout(status)
    self.v2120_network_status=QLabel("SENSOR NETWORK: CHECKING");self.v2120_network_status.setStyleSheet("font-size:16px;font-weight:900");sh.addWidget(self.v2120_network_status)
    sh.addStretch()
    b=QPushButton("CONNECT / RECONNECT MQTT");b.setObjectName("primary");b.clicked.connect(self.connect_mqtt_dialog);sh.addWidget(b)
    b=QPushButton("DEVICE PROVISIONING");b.clicked.connect(lambda:self.go("Device Provisioning"));sh.addWidget(b)
    b=QPushButton("THRESHOLDS");b.clicked.connect(lambda:self.go("Thresholds"));sh.addWidget(b)
    l.addWidget(status)

    f,v=self.panel("Live Tank Telemetry","Values are received from real controller packets. Missing or failed sensors remain unavailable instead of being filled with simulated data.")
    self.v2120_tank_table=self.modern_table(["Tank","State","Temp °F","pH","Level %","Leak","ORP mV","EC µS/cm","TDS ppm","DO mg/L","DO %","Flow GPH","SG","Controller","Last Update"])
    self.v2120_tank_table.setAlternatingRowColors(True);v.addWidget(self.v2120_tank_table);l.addWidget(f,2)

    f,v=self.panel("AquaNode Controller Health","Controller firmware, network quality and sensor-health information are updated from each telemetry packet.")
    self.v2120_controller_table=self.modern_table(["Controller","Tank","Firmware","IP Address","RSSI","Voltage","Capabilities","Health / Fault","Last Seen"])
    v.addWidget(self.v2120_controller_table);l.addWidget(f,1)
    return w


def _provision_dialog(self, device=None):
    d,outer,f=_dialog_shell(self,"Edit AquaNode" if device else "Register AquaNode",600)
    name=QLineEdit(device.name if device else "")
    cid=QLineEdit(device.controller_id if device else "AQUANODE-")
    tank=QComboBox();tank.addItem("Unassigned",None)
    with Session() as s:
        for t in s.query(Tank).filter(Tank.active==True).order_by(Tank.name):tank.addItem(t.name,t.id)  # noqa: E712
    if device and device.tank_id is not None:
        i=tank.findData(device.tank_id);tank.setCurrentIndex(i if i>=0 else 0)
    caps=QLineEdit(device.sensor_capabilities if device else "temperature, ph, water_level, leak_detected, orp_mv, ec_us_cm, tds_ppm, dissolved_oxygen_mg_l, flow_rate_gph")
    notes=QTextEdit();notes.setMaximumHeight(100);notes.setPlaceholderText("Controller location, enclosure, probe IDs, maintenance notes…")
    f.addRow("Controller Name",name);f.addRow("Controller ID",cid);f.addRow("Tank",tank);f.addRow("Sensor Capabilities",caps);f.addRow("Notes",notes)
    hint=QLabel("Firmware telemetry topic is automatic: dpn/aqualabs/tanks/<tank>/telemetry\nCommand topic: dpn/aqualabs/controllers/<controller-id>/command");hint.setWordWrap(True);hint.setObjectName("subtitle");f.addRow("MQTT",hint)
    bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);f.addRow(bb)
    return d,name,cid,tank,caps,notes


def provision_controller_v2120(self):
    d,name,cid,tank,caps,notes=_provision_dialog(self)
    if d.exec()!=QDialog.Accepted:return
    controller_id=cid.text().strip()
    if not controller_id or not name.text().strip():
        QMessageBox.warning(self,"AquaNode","Controller name and Controller ID are required.");return
    topic=f"dpn/aqualabs/controllers/{controller_id}/command"
    try:
        with Session() as s:
            if s.query(Device).filter_by(controller_id=controller_id).first():
                raise ValueError("That Controller ID is already registered.")
            s.add(Device(tank_id=tank.currentData(),name=name.text().strip(),device_type="DPN AquaNode Controller",topic=topic,enabled=True,online=False,controller_id=controller_id,sensor_capabilities=caps.text().strip(),last_fault=notes.toPlainText().strip()))
            s.add(Audit(employee_id=getattr(getattr(self,"e",None),"id",None),action="AQUANODE_REGISTER",details=f"Registered {controller_id} -> tank {tank.currentText()}"));s.commit()
    except Exception as ex:
        QMessageBox.critical(self,"AquaNode",str(ex));return
    self.refresh()


def _selected_aquanode(self):
    table=getattr(self,"v2120_provision_table",None)
    if table is None or table.currentRow()<0:return None
    item=table.item(table.currentRow(),0)
    if not item:return None
    did=item.data(Qt.UserRole)
    if not did:return None
    with Session() as s:return s.get(Device,int(did))


def _publish_controller(self,device,payload,title="AquaNode Command"):
    if not device:return False
    gateway=getattr(self,"mqtt",None)
    if not gateway or not gateway.connected:
        QMessageBox.warning(self,title,"The MQTT sensor network is not connected. Connect/reconnect MQTT first.");return False
    try:
        gateway.publish(device.topic,payload)
        with Session() as s:s.add(Audit(employee_id=getattr(getattr(self,"e",None),"id",None),action="AQUANODE_COMMAND",details=f"{device.controller_id}: {payload}"));s.commit()
        return True
    except Exception as exc:
        QMessageBox.critical(self,title,str(exc));return False


def aquanode_sample_now_v2120(self):
    d=_selected_aquanode(self)
    if not d:QMessageBox.information(self,"AquaNode","Select a controller first.");return
    if _publish_controller(self,d,{"command":"sample_now"}):QMessageBox.information(self,"AquaNode","Immediate sensor sample requested.")


def aquanode_reboot_v2120(self):
    d=_selected_aquanode(self)
    if not d:QMessageBox.information(self,"AquaNode","Select a controller first.");return
    if QMessageBox.question(self,"Reboot AquaNode",f"Reboot {d.name}? Monitoring will be briefly unavailable.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    _publish_controller(self,d,{"command":"reboot"},"Reboot AquaNode")


def aquanode_clear_alarm_v2120(self):
    d=_selected_aquanode(self)
    if not d:QMessageBox.information(self,"AquaNode","Select a controller first.");return
    _publish_controller(self,d,{"command":"clear_local_alarm"},"Clear AquaNode Alarm")


def aquanode_calibrate_v2120(self):
    d=_selected_aquanode(self)
    if not d:QMessageBox.information(self,"AquaNode Calibration","Select a controller first.");return
    dlg,outer,f=_dialog_shell(self,f"Calibrate {d.name}",600)
    sensor=QComboBox();sensor.addItems(["pH","ORP","EC","DO"])
    action=QComboBox();reference=QDoubleSpinBox();reference.setRange(-1000000,1000000);reference.setDecimals(4);reference.setValue(7.0)
    note=QLabel();note.setWordWrap(True);note.setObjectName("subtitle")
    actions={"pH":["mid","low","high","clear"],"ORP":["point","clear"],"EC":["dry","low","high","clear"],"DO":["air","zero","clear"]}
    def reset_actions():
        action.clear();action.addItems(actions[sensor.currentText()]);
        hints={"pH":"Use fresh pH reference solution. Typical points are 7.000 mid, 4.000 low and 10.000 high.","ORP":"Use the actual mV value printed for the ORP calibration solution.","EC":"Use dry plus the conductivity reference value required by the installed probe/range.","DO":"Use the probe/interface procedure for air (100%) and optional zero-oxygen calibration."}
        note.setText(hints[sensor.currentText()])
    sensor.currentTextChanged.connect(reset_actions);reset_actions()
    f.addRow("Sensor",sensor);f.addRow("Action",action);f.addRow("Reference value",reference);f.addRow("",note)
    bb=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);bb.accepted.connect(dlg.accept);bb.rejected.connect(dlg.reject);outer.addWidget(bb)
    if dlg.exec()!=QDialog.Accepted:return
    sn=sensor.currentText().lower();act=action.currentText().lower();needs_ref=(sn=="ph" and act in {"mid","low","high"}) or (sn=="orp" and act=="point") or (sn=="ec" and act in {"low","high"})
    payload={"command":"calibrate","sensor":sn,"action":act}
    if needs_ref:payload["reference"]=reference.value()
    if QMessageBox.question(self,"Confirm Calibration",f"Send calibration command to {d.name}?\n\nSensor: {sensor.currentText()}\nAction: {act}"+(f"\nReference: {reference.value():g}" if needs_ref else "")+"\n\nOnly continue when the probe is in the correct reference condition/solution.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    if _publish_controller(self,d,payload,"AquaNode Calibration"):
        with Session() as s:
            live=s.get(Device,d.id)
            s.add(SensorCalibration(device_id=d.id,tank_id=live.tank_id if live else d.tank_id,controller_id=d.controller_id,sensor_type=sn.upper(),calibration_point=act,reference_value=reference.value() if needs_ref else None,result="COMMAND_SENT",notes="Calibration command sent over MQTT",performed_by_id=getattr(getattr(self,"e",None),"id",None),performed_at=datetime.now()));s.commit()
        QMessageBox.information(self,"AquaNode Calibration","Calibration command sent and recorded in Aqua Labs history.")


def device_provisioning_v2120(self):
    w,l=self.page_shell("DPN AquaNode Provisioning","Register tank microcontrollers, bind them to tanks and verify telemetry/firmware health",[("＋ REGISTER AQUANODE",self.v2120_provision_controller,"primary")])
    f,v=self.panel("Controller Protocol","AquaNode controllers auto-discover when they publish valid telemetry. Manual registration is available when you want to reserve an identity before the hardware is installed.")
    info=QLabel(f"Telemetry wildcard: {SENSOR_WILDCARD}\nRequired packet identity: tank + controller_id\nSupported metrics: temperature, pH, level, leak, ORP, EC/TDS, dissolved oxygen, flow and salinity/specific gravity.");info.setWordWrap(True);info.setObjectName("subtitle");v.addWidget(info);l.addWidget(f)
    commands=QHBoxLayout();
    for text,slot in [("SAMPLE NOW",self.v2120_aquanode_sample),("CALIBRATE PROBE",self.v2120_aquanode_calibrate),("CLEAR LOCAL ALARM",self.v2120_aquanode_clear_alarm),("REBOOT CONTROLLER",self.v2120_aquanode_reboot)]:
        b=QPushButton(text);b.clicked.connect(slot);commands.addWidget(b)
    commands.addStretch();l.addLayout(commands)
    f,v=self.panel("Registered AquaNode Controllers","Controllers discovered from real telemetry are added here automatically. Select a controller to sample, calibrate or service it. Use Devices for general-purpose pumps, heaters, gateways and other hardware.")
    self.v2120_provision_table=self.modern_table(["Controller ID","Name","Tank","Firmware","Online","IP","RSSI","Capabilities","Last Seen"]);v.addWidget(self.v2120_provision_table);l.addWidget(f,1)
    return w


def refresh_v2120_sensor_ui(self):
    now=datetime.now()
    with Session() as s:
        tanks=s.query(Tank).filter(Tank.active==True).order_by(Tank.name).all()  # noqa: E712
        controllers=s.query(Device).filter(Device.device_type=="DPN AquaNode Controller").order_by(Device.name).all()
        online=[]
        for d in controllers:
            age=(now-d.last_seen).total_seconds() if d.last_seen else 999999
            is_online=bool(d.enabled and d.last_seen and age<=45)
            d.online=is_online
            if is_online:online.append(d)
        s.commit()

        if hasattr(self,"v2120_tank_count"):self.v2120_tank_count.setText(str(len(tanks)))
        if hasattr(self,"v2120_controller_count"):self.v2120_controller_count.setText(str(len(online)))
        faults=[d for d in controllers if (d.last_fault or "").strip()]
        if hasattr(self,"v2120_fault_count"):self.v2120_fault_count.setText(str(len(faults)))
        critical=s.query(Alert).filter_by(acknowledged=False,severity="CRITICAL").count()
        if hasattr(self,"v2120_critical_count"):self.v2120_critical_count.setText(str(critical))
        if hasattr(self,"v2120_network_status"):
            connected=bool(getattr(getattr(self,"mqtt",None),"connected",False))
            err=str(getattr(self,"_v2120_mqtt_error","") or "")
            self.v2120_network_status.setText("SENSOR NETWORK: CONNECTED" if connected else ("SENSOR NETWORK: OFFLINE" + (f" — {err[:80]}" if err else "")))
            self.v2120_network_status.setStyleSheet(f"font-size:16px;font-weight:900;color:{'#22C55E' if connected else '#F59E0B'}")

        if hasattr(self,"v2120_tank_table"):
            self.v2120_tank_table.setRowCount(len(tanks))
            for r,t in enumerate(tanks):
                m=latest_metrics_for_tank(s,t.id)
                ctrl=next((d for d in controllers if d.tank_id==t.id),None)
                leak=_metric(m,"leak_detected")
                vals=[
                    t.name,t.status,_fmt(_metric(m,"temperature"),1),_fmt(_metric(m,"ph"),3),_fmt(_metric(m,"water_level"),1),
                    "LEAK" if leak is not None and leak>=0.5 else ("DRY" if leak is not None else "—"),
                    _fmt(_metric(m,"orp_mv"),0),_fmt(_metric(m,"ec_us_cm"),0),_fmt(_metric(m,"tds_ppm"),0),
                    _fmt(_metric(m,"dissolved_oxygen_mg_l"),2),_fmt(_metric(m,"dissolved_oxygen_percent"),1),
                    _fmt(_metric(m,"flow_rate_gph"),1),_fmt(_metric(m,"salinity"),4),
                    ctrl.name if ctrl else "—",_last_time(m).strftime("%H:%M:%S") if _last_time(m) else "—",
                ]
                for c,val in enumerate(vals):
                    item=QTableWidgetItem(str(val));item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    if c==5 and val=="LEAK":item.setForeground(QColor("#FCA5A5"))
                    if c==1 and val=="CRITICAL":item.setForeground(QColor("#FCA5A5"))
                    self.v2120_tank_table.setItem(r,c,item)

        def controller_rows(table):
            if table is None:return
            table.setRowCount(len(controllers))
            for r,d in enumerate(controllers):
                tank=s.get(Tank,d.tank_id).name if d.tank_id else "Unassigned"
                age=(now-d.last_seen).total_seconds() if d.last_seen else 999999
                is_online=bool(d.enabled and d.last_seen and age<=45)
                health=(d.last_fault or "").strip() or ("ONLINE" if is_online else "OFFLINE")
                if table is getattr(self,"v2120_controller_table",None):
                    vals=[d.name,tank,d.firmware_version or "—",d.ip_address or "—",_fmt(d.rssi_dbm,0," dBm"),_fmt(d.supply_voltage,2," V"),d.sensor_capabilities or "—",health,d.last_seen.strftime("%H:%M:%S") if d.last_seen else "—"]
                else:
                    vals=[d.controller_id or "—",d.name,tank,d.firmware_version or "—","YES" if is_online else "NO",d.ip_address or "—",_fmt(d.rssi_dbm,0," dBm"),d.sensor_capabilities or "—",d.last_seen.strftime("%Y-%m-%d %H:%M:%S") if d.last_seen else "—"]
                for c,val in enumerate(vals):
                    item=QTableWidgetItem(str(val));item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    if c==0:item.setData(Qt.UserRole,d.id)
                    table.setItem(r,c,item)
        controller_rows(getattr(self,"v2120_controller_table",None))
        controller_rows(getattr(self,"v2120_provision_table",None))


def page_v2120(self,name):
    if name=="Tank Control":return tank_control_v2120(self)
    if name=="Device Provisioning":return device_provisioning_v2120(self)
    return self._v2120_old_page(name)


def refresh_v2120(self,*a,**kw):
    result=self._v2120_old_refresh(*a,**kw)
    if getattr(self,"current_page","") in {"Tank Control","Device Provisioning","Dashboard"}:
        try:refresh_v2120_sensor_ui(self)
        except Exception as exc:_LOG.warning("AquaNode UI refresh failed: %s",exc)
    return result


def apply_modern_ui_v2120(Main):
    Main._v2120_old_page=Main.page;Main.page=page_v2120
    Main._v2120_old_refresh=Main.refresh;Main.refresh=refresh_v2120
    Main.process_telemetry=process_telemetry_v2120
    Main.connect_mqtt_dialog=connect_mqtt_dialog_v2120
    Main.v2120_auto_connect_mqtt=auto_connect_mqtt_v2120
    Main.v2120_provision_controller=provision_controller_v2120
    Main.v2120_aquanode_sample=aquanode_sample_now_v2120
    Main.v2120_aquanode_reboot=aquanode_reboot_v2120
    Main.v2120_aquanode_clear_alarm=aquanode_clear_alarm_v2120
    Main.v2120_aquanode_calibrate=aquanode_calibrate_v2120
    old_init=Main.__init__
    def init(self,*a,**kw):
        old_init(self,*a,**kw)
        try:
            who=str(getattr(getattr(self,"e",None),"name","") or "")
            self.setWindowTitle(window_title(who))
        except Exception as exc: _LOG.debug("AquaNode window-title update failed", exc_info=exc)
        QTimer.singleShot(1200,lambda:self.v2120_auto_connect_mqtt())
    Main.__init__=init
