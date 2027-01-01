"""DPN AquaNode tank-controller telemetry normalization and persistence.

The microcontroller publishes real measurements; this module never invents
missing probe values. Individual measurements are retained in SensorMeasurement
so a failed/missing probe does not prevent the healthy probes from being stored.
A legacy aggregate Reading is also written when the four original dashboard
metrics are present, keeping the existing Aqua Labs UI/reporting compatible.
"""
from __future__ import annotations

import json
import logging
import math
from datetime import datetime
from typing import Any

from .db import Session, Tank, Reading, Device, Threshold, Alert, SensorMeasurement

_LOG = logging.getLogger(__name__)

METRIC_UNITS = {
    "temperature": "F",
    "ph": "pH",
    "salinity": "SG",
    "salinity_psu": "PSU",
    "water_level": "%",
    "leak_detected": "bool",
    "orp_mv": "mV",
    "ec_us_cm": "uS/cm",
    "tds_ppm": "ppm",
    "dissolved_oxygen_mg_l": "mg/L",
    "dissolved_oxygen_percent": "%",
    "flow_rate_gph": "GPH",
    "flow_total_gallons": "gal",
    "supply_voltage": "V",
    "rssi_dbm": "dBm",
}

ALIASES = {
    "temperature": ("temperature", "temperature_f", "temp_f"),
    "ph": ("ph",),
    "salinity": ("salinity", "specific_gravity", "sg"),
    "salinity_psu": ("salinity_psu", "salinity_ppt", "psu"),
    "water_level": ("water_level", "water_level_percent", "level_percent", "level"),
    "orp_mv": ("orp_mv", "orp"),
    "ec_us_cm": ("ec_us_cm", "ec", "conductivity_us_cm", "conductivity"),
    "tds_ppm": ("tds_ppm", "tds"),
    "dissolved_oxygen_mg_l": ("dissolved_oxygen_mg_l", "do_mg_l", "do"),
    "dissolved_oxygen_percent": ("dissolved_oxygen_percent", "do_percent", "do_saturation"),
    "flow_rate_gph": ("flow_rate_gph", "flow_gph", "flow"),
    "flow_total_gallons": ("flow_total_gallons", "flow_total", "total_gallons"),
    "supply_voltage": ("supply_voltage", "voltage"),
    "rssi_dbm": ("rssi_dbm", "rssi"),
}


def _number(value: Any):
    if value is None or isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def _bool(value: Any):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        v = value.strip().lower()
        if v in {"1", "true", "yes", "wet", "leak", "detected", "alarm"}:
            return True
        if v in {"0", "false", "no", "dry", "clear", "normal"}:
            return False
    return None


def _first(mapping: dict, names):
    for name in names:
        if name in mapping and mapping[name] is not None:
            return mapping[name]
    return None


def normalize_payload(data: dict) -> dict:
    """Normalize v2.12 AquaNode or compatible flat/nested telemetry."""
    if not isinstance(data, dict):
        return {}
    metrics = {}
    nested = data.get("metrics")
    source = dict(data)
    if isinstance(nested, dict):
        source.update(nested)

    # Temperature is stored in Fahrenheit to preserve the existing Aqua Labs UI.
    temp = _number(_first(source, ALIASES["temperature"]))
    if temp is None:
        temp_c = _number(_first(source, ("temperature_c", "temp_c")))
        if temp_c is not None:
            temp = temp_c * 9.0 / 5.0 + 32.0
    elif str(source.get("temperature_unit") or "F").upper().startswith("C"):
        temp = temp * 9.0 / 5.0 + 32.0
    if temp is not None:
        metrics["temperature"] = temp

    for canonical, aliases in ALIASES.items():
        if canonical in {"temperature", "supply_voltage", "rssi_dbm"}:
            continue
        value = _number(_first(source, aliases))
        if value is not None:
            metrics[canonical] = value

    leak = _bool(_first(source, ("leak_detected", "leak", "leak_alarm")))
    if leak is not None:
        metrics["leak_detected"] = leak

    # Telemetry metadata, intentionally kept separate from water chemistry.
    voltage = _number(_first(source, ALIASES["supply_voltage"]))
    rssi = _number(_first(source, ALIASES["rssi_dbm"]))
    health = data.get("sensor_health") if isinstance(data.get("sensor_health"), dict) else {}
    faults = data.get("sensor_faults")
    if isinstance(faults, str):
        faults = [x.strip() for x in faults.split(",") if x.strip()]
    elif not isinstance(faults, list):
        faults = []

    capabilities = data.get("capabilities")
    if not isinstance(capabilities, list):
        capabilities = list(metrics.keys())

    return {
        "tank": str(data.get("tank") or data.get("tank_name") or "").strip(),
        "tank_id": data.get("tank_id"),
        "controller_id": str(data.get("controller_id") or data.get("device_id") or "").strip(),
        "controller_name": str(data.get("controller_name") or data.get("device_name") or "").strip(),
        "firmware_version": str(data.get("firmware_version") or data.get("firmware") or "").strip(),
        "ip_address": str(data.get("ip_address") or data.get("ip") or "").strip(),
        "mac_address": str(data.get("mac_address") or data.get("mac") or "").strip(),
        "uptime_s": _number(data.get("uptime_s")),
        "sequence": data.get("sequence"),
        "supply_voltage": voltage,
        "rssi_dbm": rssi,
        "sensor_health": health,
        "sensor_faults": faults,
        "capabilities": [str(x) for x in capabilities if str(x).strip()],
        "metrics": metrics,
        "raw": data,
    }


def _find_tank(session, normalized: dict):
    tank_id = normalized.get("tank_id")
    if tank_id not in (None, ""):
        try:
            t = session.get(Tank, int(tank_id))
            if t:
                return t
        except (TypeError, ValueError):
            pass
    name = normalized.get("tank")
    if name:
        return session.query(Tank).filter_by(name=name).first()
    return None


def _get_or_create_controller(session, tank: Tank, normalized: dict, topic: str, when: datetime):
    cid = normalized.get("controller_id") or ""
    device = session.query(Device).filter_by(controller_id=cid).first() if cid else None
    if device is None and cid:
        command_topic = f"dpn/aqualabs/controllers/{cid}/command"
        device = Device(
            tank_id=tank.id,
            name=normalized.get("controller_name") or f"DPN AquaNode {cid}",
            device_type="DPN AquaNode Controller",
            topic=command_topic,
            enabled=True,
            online=True,
            controller_id=cid,
        )
        session.add(device)
        session.flush()
    if device is None:
        # A manually provisioned MQTT Gateway can still receive telemetry.
        device = session.query(Device).filter_by(tank_id=tank.id, device_type="MQTT Gateway").first()
    if device:
        device.tank_id = tank.id
        device.online = True
        device.last_seen = when
        if cid:
            device.controller_id = cid
        if normalized.get("firmware_version"):
            device.firmware_version = normalized["firmware_version"]
        if normalized.get("ip_address"):
            device.ip_address = normalized["ip_address"]
        if normalized.get("mac_address"):
            device.mac_address = normalized["mac_address"]
        device.rssi_dbm = normalized.get("rssi_dbm")
        device.supply_voltage = normalized.get("supply_voltage")
        device.sensor_capabilities = ", ".join(normalized.get("capabilities") or [])
        device.sensor_health_json = json.dumps(normalized.get("sensor_health") or {}, separators=(",", ":"))
        device.last_fault = ", ".join(normalized.get("sensor_faults") or [])
    return device


def _add_alert_once(session, tank_id: int, severity: str, message: str):
    existing = (
        session.query(Alert)
        .filter(Alert.tank_id == tank_id, Alert.acknowledged == False, Alert.message == message)  # noqa: E712
        .first()
    )
    if not existing:
        session.add(Alert(tank_id=tank_id, severity=severity, message=message))
        return True
    if existing.severity != severity:
        existing.severity = severity
    return False


def ingest_telemetry(topic: str, data: dict, when: datetime | None = None) -> dict:
    """Persist one AquaNode telemetry packet and evaluate configured thresholds."""
    when = when or datetime.now()
    normalized = normalize_payload(data)
    metrics = normalized.get("metrics") or {}
    if not normalized or not metrics:
        return {"accepted": False, "reason": "no valid measurements"}

    with Session() as s:
        tank = _find_tank(s, normalized)
        if tank is None:
            return {"accepted": False, "reason": "tank not found", "tank": normalized.get("tank")}
        if not tank.active or tank.status == "RETIRED":
            return {"accepted": False, "reason": "tank retired", "tank": tank.name}

        device = _get_or_create_controller(s, tank, normalized, topic, when)
        device_id = device.id if device else None
        health = normalized.get("sensor_health") or {}

        stored = 0
        for metric, value in metrics.items():
            if isinstance(value, bool):
                numeric = 1.0 if value else 0.0
            else:
                numeric = _number(value)
            if numeric is None:
                continue
            quality = str(health.get(metric) or health.get(metric.replace("_mv", "")) or "GOOD").upper()
            s.add(SensorMeasurement(
                tank_id=tank.id,
                device_id=device_id,
                controller_id=normalized.get("controller_id") or "",
                metric=metric,
                value=numeric,
                unit=METRIC_UNITS.get(metric, ""),
                quality=quality[:40],
                created_at=when,
            ))
            stored += 1

        # Keep the original aggregate Reading for all existing dashboards when
        # the controller supplied the four legacy core fields.
        required = ("temperature", "ph", "salinity", "water_level")
        if all(k in metrics for k in required):
            s.add(Reading(
                tank_id=tank.id,
                created_at=when,
                temperature=float(metrics["temperature"]),
                ph=float(metrics["ph"]),
                salinity=float(metrics["salinity"]),
                water_level=float(metrics["water_level"]),
                orp_mv=metrics.get("orp_mv"),
                ec_us_cm=metrics.get("ec_us_cm"),
                tds_ppm=metrics.get("tds_ppm"),
                dissolved_oxygen_mg_l=metrics.get("dissolved_oxygen_mg_l"),
                dissolved_oxygen_percent=metrics.get("dissolved_oxygen_percent"),
                flow_rate_gph=metrics.get("flow_rate_gph"),
                flow_total_gallons=metrics.get("flow_total_gallons"),
                leak_detected=bool(metrics.get("leak_detected", False)),
                salinity_psu=metrics.get("salinity_psu"),
                controller_id=normalized.get("controller_id") or "",
                firmware_version=normalized.get("firmware_version") or "",
                rssi_dbm=normalized.get("rssi_dbm"),
                supply_voltage=normalized.get("supply_voltage"),
                sensor_faults=", ".join(normalized.get("sensor_faults") or []),
                raw_payload=json.dumps(normalized.get("raw") or {}, separators=(",", ":"))[:16000],
                source="AQUANODE",
                updated_at=when,
            ))

        severities = []
        alerts_created = 0
        if metrics.get("leak_detected") is True:
            msg = f"{tank.name}: LEAK DETECTED by {normalized.get('controller_id') or 'tank controller'}"
            alerts_created += int(_add_alert_once(s, tank.id, "CRITICAL", msg))
            severities.append("CRITICAL")

        faults = normalized.get("sensor_faults") or []
        if faults:
            msg = f"{tank.name}: controller sensor fault(s): {', '.join(faults)}"
            alerts_created += int(_add_alert_once(s, tank.id, "WARNING", msg))
            severities.append("WARNING")

        thresholds = s.query(Threshold).filter_by(tank_id=tank.id, enabled=True).all()
        for th in thresholds:
            metric = str(th.metric or "").strip()
            aliases = {
                "flow": "flow_rate_gph",
                "orp": "orp_mv",
                "ec": "ec_us_cm",
                "tds": "tds_ppm",
                "do": "dissolved_oxygen_mg_l",
                "dissolved_oxygen": "dissolved_oxygen_mg_l",
            }
            metric = aliases.get(metric, metric)
            if metric == "leak_detected":
                continue
            val = _number(metrics.get(metric))
            if val is None:
                continue
            severity = None
            if th.low_critical is not None and val < th.low_critical:
                severity = "CRITICAL"
            elif th.high_critical is not None and val > th.high_critical:
                severity = "CRITICAL"
            elif th.low_warning is not None and val < th.low_warning:
                severity = "WARNING"
            elif th.high_warning is not None and val > th.high_warning:
                severity = "WARNING"
            if severity:
                msg = f"{tank.name}: {metric}={val:g} {METRIC_UNITS.get(metric,'')} outside configured {severity.lower()} threshold".strip()
                alerts_created += int(_add_alert_once(s, tank.id, severity, msg))
                severities.append(severity)

        if tank.status not in {"MAINTENANCE", "RETIRED"}:
            tank.status = "CRITICAL" if "CRITICAL" in severities else ("WARNING" if "WARNING" in severities else "NORMAL")
        s.commit()
        return {
            "accepted": True,
            "tank_id": tank.id,
            "tank": tank.name,
            "controller_id": normalized.get("controller_id") or "",
            "device_id": device_id,
            "measurements": stored,
            "alerts_created": alerts_created,
            "status": tank.status,
        }


def latest_metrics_for_tank(session, tank_id: int) -> dict[str, tuple[float, str, datetime, str]]:
    """Return latest value/unit/time/quality per metric for a tank."""
    rows = (
        session.query(SensorMeasurement)
        .filter_by(tank_id=tank_id)
        .order_by(SensorMeasurement.created_at.desc(), SensorMeasurement.id.desc())
        .limit(500)
        .all()
    )
    out = {}
    for row in rows:
        if row.metric not in out:
            out[row.metric] = (row.value, row.unit, row.created_at, row.quality)
    return out


def ingest_controller_status(topic: str, data: dict, when: datetime | None = None) -> dict:
    """Process AquaNode retained/LWT online status without creating measurements."""
    when=when or datetime.now()
    if not isinstance(data,dict):return {"accepted":False,"reason":"invalid status"}
    cid=str(data.get("controller_id") or "").strip()
    tank_name=str(data.get("tank") or data.get("tank_name") or "").strip()
    if not cid:return {"accepted":False,"reason":"missing controller_id"}
    with Session() as s:
        dev=s.query(Device).filter_by(controller_id=cid).first()
        tank=s.query(Tank).filter_by(name=tank_name).first() if tank_name else None
        if dev is None and tank is not None:
            dev=Device(tank_id=tank.id,name=str(data.get("controller_name") or f"DPN AquaNode {cid}"),device_type="DPN AquaNode Controller",topic=f"dpn/aqualabs/controllers/{cid}/command",enabled=True,online=False,controller_id=cid)
            s.add(dev);s.flush()
        if dev is None:return {"accepted":False,"reason":"controller not provisioned"}
        status=str(data.get("status") or "").strip().lower()
        dev.online=status=="online"
        if dev.online:dev.last_seen=when
        if data.get("firmware_version"):dev.firmware_version=str(data.get("firmware_version"))
        if data.get("ip_address"):dev.ip_address=str(data.get("ip_address"))
        if data.get("mac_address"):dev.mac_address=str(data.get("mac_address"))
        rssi=_number(data.get("rssi_dbm"));dev.rssi_dbm=rssi if rssi is not None else dev.rssi_dbm
        s.commit();return {"accepted":True,"controller_id":cid,"online":dev.online}
