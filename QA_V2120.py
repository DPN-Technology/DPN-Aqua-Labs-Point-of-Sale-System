"""v2.12.0 regression: DPN AquaNode full tank sensor telemetry + firmware package."""
from __future__ import annotations

import os, tempfile
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parent
ver=tuple(int(x) for x in (ROOT/'VERSION').read_text(encoding='utf-8').strip().split('.'))
assert ver >= (2,12,0)

ui=(ROOT/'app'/'modern_ui_v2120.py').read_text(encoding='utf-8')
telemetry=(ROOT/'app'/'sensor_telemetry.py').read_text(encoding='utf-8')
db=(ROOT/'app'/'db.py').read_text(encoding='utf-8')
main=(ROOT/'app'/'main.py').read_text(encoding='utf-8')
firmware=(ROOT/'controller_firmware'/'DPN_AquaNode_ESP32'/'src'/'main.cpp').read_text(encoding='utf-8')
config=(ROOT/'controller_firmware'/'DPN_AquaNode_ESP32'/'include'/'dpn_config.example.h').read_text(encoding='utf-8')
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
installer=(ROOT/'installer'/'DPN_Aqua_Labs.iss').read_text(encoding='utf-8')

for marker in [
    'DPN AquaNode Tank Sensor Command Center','dpn/aqualabs/tanks/+/telemetry',
    'Controllers Online','Sensor Faults','ORP mV','EC µS/cm','DO mg/L','Flow GPH',
    'DPN AquaNode Provisioning'
]: assert marker in ui, marker
for marker in [
    'SensorMeasurement','SensorCalibration','orp_mv','ec_us_cm','tds_ppm',
    'dissolved_oxygen_mg_l','flow_rate_gph','leak_detected','sensor_health_json'
]: assert marker in db, marker
for marker in ['def normalize_payload','def ingest_telemetry','def ingest_controller_status','latest_metrics_for_tank']:
    assert marker in telemetry, marker
assert 'apply_modern_ui_v2120(Main)' in main
assert main.rfind('apply_modern_ui_v2120(Main)') > main.rfind('apply_modern_ui_v2116(Main)')
for marker in ['DPN_EZO_DO_ADDR','DPN_EZO_ORP_ADDR','DPN_EZO_PH_ADDR','DPN_EZO_EC_ADDR','sampleAndPublish','handleCommand','leak_detected','flow_rate_gph']:
    assert marker in firmware+config, marker
for address in ['0x61','0x62','0x63','0x64']:
    assert address in config, address
assert 'Controller Firmware' in build and 'DPN_AquaNode_ESP32' in build
assert 'Controller Firmware' in installer
assert 'QA_V2120.py' in build

with tempfile.TemporaryDirectory(prefix='dpn-v2120-') as td:
    os.environ['LOCALAPPDATA']=td
    os.environ['DPN_FORCE_LOCAL_DATABASE']='1'
    from app.db import init_db, Session, engine, Tank, Reading, Device, SensorMeasurement, Threshold, Alert
    from sqlalchemy.orm import close_all_sessions
    from app.sensor_telemetry import normalize_payload, ingest_telemetry, ingest_controller_status, latest_metrics_for_tank
    try:
        init_db()
        with Session() as s:
            tank=Tank(name='QA Reef 1',location='QA',tank_type='Reef',capacity_gallons=120,status='NORMAL',active=True)
            s.add(tank);s.flush();tid=tank.id
            s.add(Threshold(tank_id=tid,metric='orp_mv',high_warning=450,high_critical=500,enabled=True))
            s.commit()

        payload={
            'schema':'dpn.aquanode.telemetry.v1','controller_id':'AQUANODE-QA-001','controller_name':'QA AquaNode',
            'tank':'QA Reef 1','firmware_version':'1.0.0','ip_address':'192.168.50.90','mac_address':'AA:BB:CC:DD:EE:FF','rssi_dbm':-55,
            'temperature_c':25.5,'ph':8.12,'water_level':96.5,'leak_detected':False,'orp_mv':525,
            'ec_us_cm':53000,'tds_ppm':26500,'salinity_psu':35.0,'salinity':1.025,
            'dissolved_oxygen_mg_l':7.8,'dissolved_oxygen_percent':102.1,'flow_rate_gph':620.0,'flow_total_gallons':1000.5,
            'sensor_health':{'temperature':'GOOD','ph':'GOOD','orp_mv':'GOOD'},'sensor_faults':[],
            'capabilities':['temperature','ph','water_level','leak_detected','orp_mv','ec_us_cm','tds_ppm','dissolved_oxygen_mg_l','flow_rate_gph']
        }
        n=normalize_payload(payload)
        assert abs(n['metrics']['temperature']-77.9)<0.05
        result=ingest_telemetry('dpn/aqualabs/tanks/qa-reef-1/telemetry',payload,datetime.now())
        assert result['accepted'] and result['measurements'] >= 12 and result['status']=='CRITICAL'
        with Session() as s:
            r=s.query(Reading).filter_by(tank_id=tid).order_by(Reading.id.desc()).first()
            assert r and abs(r.temperature-77.9)<0.05 and r.orp_mv==525 and r.ec_us_cm==53000
            assert r.tds_ppm==26500 and r.dissolved_oxygen_mg_l==7.8 and r.flow_rate_gph==620.0
            d=s.query(Device).filter_by(controller_id='AQUANODE-QA-001').first()
            assert d and d.device_type=='DPN AquaNode Controller' and d.firmware_version=='1.0.0' and d.online is True
            assert s.query(SensorMeasurement).filter_by(tank_id=tid).count() >= 12
            latest=latest_metrics_for_tank(s,tid)
            assert latest['orp_mv'][0]==525 and latest['flow_rate_gph'][0]==620.0
            assert s.query(Alert).filter(Alert.message.like('%orp_mv%')).count()==1

        # Partial real telemetry remains useful: a leak event is retained even if a chemistry probe is unavailable.
        leak={'controller_id':'AQUANODE-QA-001','tank':'QA Reef 1','leak_detected':True,'sensor_health':{'leak_sensor':'GOOD'}}
        result=ingest_telemetry('dpn/aqualabs/tanks/qa-reef-1/telemetry',leak,datetime.now())
        assert result['accepted'] and result['status']=='CRITICAL'
        with Session() as s:
            assert s.query(SensorMeasurement).filter_by(tank_id=tid,metric='leak_detected').count()>=1
            assert s.query(Alert).filter(Alert.message.like('%LEAK DETECTED%')).count()==1

        status=ingest_controller_status('dpn/aqualabs/controllers/AQUANODE-QA-001/status',{'controller_id':'AQUANODE-QA-001','tank':'QA Reef 1','status':'offline'},datetime.now())
        assert status['accepted'] and status['online'] is False
        with Session() as s:
            d=s.query(Device).filter_by(controller_id='AQUANODE-QA-001').first(); assert d.online is False
    finally:
        # Windows holds SQLite files open while SQLAlchemy retains pooled handles.
        # Release all ORM sessions and pooled connections before TemporaryDirectory
        # attempts to remove the isolated QA database. This also preserves the
        # original assertion/traceback instead of masking it with WinError 32.
        close_all_sessions()
        engine.dispose(close=True)
        import gc, time
        gc.collect()
        time.sleep(0.05)

print('PASS: v2.12.0 DPN AquaNode sensor telemetry + firmware package.')
