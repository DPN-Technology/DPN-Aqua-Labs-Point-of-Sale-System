"""Automatic preventive-maintenance scheduling for DPN Aqua Labs.

The scheduler is intentionally database-driven and idempotent. Every tank receives
standard daily/weekly/monthly recurring schedules, and each occurrence gets a
unique work-order key so multiple processes can safely run a reconciliation pass.
Completed/cancelled work orders are never deleted; they form the service history.
"""
from __future__ import annotations

import calendar
import logging
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError

from .db import (
    Audit, MaintenanceSchedule, MaintenanceWorkOrder, Session, Tank,
)

_LOG = logging.getLogger(__name__)

DEFAULT_TANK_MAINTENANCE = (
    ("daily_health", "Visual livestock & tank health inspection", "DAILY", "HIGH", "Inspect livestock behavior, visible disease/stress, water clarity, leaks, unusual noise, and immediate life-support concerns. Record anything requiring follow-up."),
    ("daily_glass", "Clean viewing glass / remove algae", "DAILY", "NORMAL", "Clean viewing surfaces using aquarium-safe tools. Remove nuisance algae without cross-contaminating tanks. Inspect seams while cleaning."),
    ("daily_life_support", "Verify temperature, water level, pumps & flow", "DAILY", "HIGH", "Verify temperature and water level are in range. Confirm return/circulation pumps, overflow, ATO and other critical life-support systems are operating normally."),
    ("weekly_water_test", "Full water-quality test & log", "WEEKLY", "HIGH", "Test and record configured water parameters. Compare against tank thresholds and investigate material changes before they become critical."),
    ("weekly_clean", "Tank cleaning / debris removal / siphon", "WEEKLY", "NORMAL", "Remove detritus and debris, clean accessible surfaces, inspect substrate and perform targeted siphoning as appropriate for this system."),
    ("weekly_plumbing", "Inspect pumps, plumbing, intakes & leak points", "WEEKLY", "HIGH", "Inspect pumps, intakes, strainers, hoses, fittings, valves, drains, overflows and leak-prone joints. Correct or escalate abnormal conditions."),
    ("weekly_water_change", "Scheduled water change / husbandry service", "WEEKLY", "NORMAL", "Perform the tank's approved water-change/husbandry procedure. Match temperature/salinity as applicable and document unusual observations."),
    ("monthly_filter", "Change / service filter media", "MONTHLY", "HIGH", "Replace or service mechanical/chemical filter media according to the tank's filtration plan. Document media changed and any abnormal loading."),
    ("monthly_deep_clean", "Deep clean pumps, intakes & overflow components", "MONTHLY", "NORMAL", "Service accessible pump/intake/overflow components, remove buildup, verify free movement and restore equipment to normal operation."),
    ("monthly_calibrate", "Calibrate probes / sensors", "MONTHLY", "HIGH", "Calibrate applicable pH, salinity, temperature or other probes using approved reference standards. Document calibration results or failed sensors."),
    ("monthly_system", "Inspect lighting & life-support equipment", "MONTHLY", "NORMAL", "Inspect lighting, heaters/chillers, power supplies, controllers, cords, mounting and general life-support condition. Document repair/replacement needs."),
)


def _advance(dt: datetime, frequency: str, interval: int = 1) -> datetime:
    interval = max(1, int(interval or 1))
    frequency = str(frequency or "WEEKLY").upper()
    if frequency == "DAILY":
        return dt + timedelta(days=interval)
    if frequency == "WEEKLY":
        return dt + timedelta(weeks=interval)
    if frequency == "MONTHLY":
        months = interval
        year = dt.year + (dt.month - 1 + months) // 12
        month = (dt.month - 1 + months) % 12 + 1
        day = min(dt.day, calendar.monthrange(year, month)[1])
        return dt.replace(year=year, month=month, day=day)
    return dt + timedelta(days=interval)


def _initial_due(now: datetime, frequency: str, due_time: str = "09:00") -> datetime:
    """First standard task is due immediately/on the current business day."""
    try:
        hh, mm = [int(x) for x in str(due_time or "09:00").split(":", 1)]
    except Exception:
        hh, mm = 9, 0
    candidate = now.replace(hour=max(0, min(hh, 23)), minute=max(0, min(mm, 59)), second=0, microsecond=0)
    # New tanks should populate work orders immediately even when configured due
    # time is later today; use now as the first due point, then recur normally.
    return min(candidate, now)


def sync_tank_schedules(session, now: datetime | None = None) -> dict:
    """Create default schedules for new tanks and retire schedules for removed tanks."""
    now = now or datetime.now()
    tanks = {int(t.id): t for t in session.query(Tank).filter(Tank.active == True).all()}
    schedules = session.query(MaintenanceSchedule).all()
    by_key = {(int(s.tank_id), str(s.auto_key)): s for s in schedules if s.tank_id is not None and s.auto_key}
    created = 0
    retired = 0
    for tank_id, tank in tanks.items():
        for index, (auto_key, title, frequency, priority, procedure) in enumerate(DEFAULT_TANK_MAINTENANCE):
            key = (tank_id, auto_key)
            if key in by_key:
                continue
            due_time = "09:00" if index < 3 else ("10:00" if frequency == "WEEKLY" else "11:00")
            sched = MaintenanceSchedule(
                tank_id=tank_id,
                auto_key=auto_key,
                title=title,
                frequency=frequency,
                interval_count=1,
                due_time=due_time,
                procedure=procedure,
                priority=priority,
                enabled=True,
                next_due_at=_initial_due(now, frequency, due_time),
                created_at=now,
                updated_at=now,
            )
            session.add(sched)
            created += 1
    # If a tank is no longer active/existing, retire the recurring schedule and
    # cancel only unfinished work. Completed work remains immutable history.
    for sched in schedules:
        if sched.tank_id is None or int(sched.tank_id) in tanks:
            continue
        if sched.enabled:
            sched.enabled = False
            sched.updated_at = now
            retired += 1
        for wo in session.query(MaintenanceWorkOrder).filter(
            MaintenanceWorkOrder.schedule_id == sched.id,
            MaintenanceWorkOrder.status.in_(["OPEN", "ASSIGNED", "IN PROGRESS", "OVERDUE"]),
        ).all():
            wo.status = "CANCELLED - TANK REMOVED"
            wo.updated_at = now
            wo.notes = ((wo.notes or "") + "\nAutomatically cancelled because the associated tank was removed.").strip()
    return {"created_schedules": created, "retired_schedules": retired}


def generate_due_work_orders(session, now: datetime | None = None, horizon_hours: int = 0) -> dict:
    """Generate all due recurring occurrences through the near-term horizon."""
    now = now or datetime.now()
    horizon = now + timedelta(hours=max(0, int(horizon_hours)))
    generated = 0
    schedules = session.query(MaintenanceSchedule).filter(MaintenanceSchedule.enabled == True).all()
    tanks = {int(t.id): t for t in session.query(Tank).all()}
    for sched in schedules:
        if sched.tank_id is not None and int(sched.tank_id) not in tanks:
            sched.enabled = False
            sched.updated_at = now
            continue
        if sched.next_due_at is None:
            sched.next_due_at = now
        guard = 0
        while sched.next_due_at <= horizon and guard < 120:
            guard += 1
            due = sched.next_due_at
            occurrence_key = f"S{sched.id}:{due:%Y%m%d%H%M}"
            exists = session.query(MaintenanceWorkOrder).filter_by(occurrence_key=occurrence_key).first()
            if not exists:
                tank = tanks.get(int(sched.tank_id)) if sched.tank_id is not None else None
                asset = tank.name if tank else "Store / Equipment"
                session.add(MaintenanceWorkOrder(
                    schedule_id=sched.id,
                    tank_id=sched.tank_id,
                    device_id=sched.device_id,
                    tank_name=tank.name if tank else "",
                    asset_name=asset,
                    title=sched.title,
                    frequency=sched.frequency,
                    priority=sched.priority,
                    due_at=due,
                    status="OPEN",
                    procedure=sched.procedure,
                    generated_automatically=True,
                    occurrence_key=occurrence_key,
                    created_at=now,
                    updated_at=now,
                ))
                generated += 1
            sched.next_due_at = _advance(due, sched.frequency, sched.interval_count)
            sched.updated_at = now
    return {"generated_work_orders": generated}


def reconcile_maintenance(session=None, now: datetime | None = None, horizon_hours: int = 0) -> dict:
    own = session is None
    s = session or Session()
    try:
        result = sync_tank_schedules(s, now)
        # Flush first so new schedule IDs exist for occurrence keys.
        s.flush()
        result.update(generate_due_work_orders(s, now, horizon_hours))
        if own:
            s.info["skip_revision"] = True
            s.commit()
        return result
    except IntegrityError:
        # Another Hub process may have generated the same occurrence concurrently.
        # Roll back and run a no-op-safe second reconciliation pass.
        s.rollback()
        if own:
            try:
                result = sync_tank_schedules(s, now)
                s.flush()
                result.update(generate_due_work_orders(s, now, horizon_hours))
                s.info["skip_revision"] = True
                s.commit()
                return result
            except Exception:
                s.rollback()
                raise
        raise
    finally:
        if own:
            s.close()


def retire_tank_maintenance(session, tank: Tank, actor_employee_id: int | None = None):
    """Detach active schedules/work from a tank before the tank row is removed."""
    now = datetime.now(); tank_id = int(tank.id); tank_name = str(tank.name or f"Tank #{tank_id}")
    schedules = session.query(MaintenanceSchedule).filter_by(tank_id=tank_id).all()
    schedule_ids = [x.id for x in schedules]
    for sched in schedules:
        sched.enabled = False; sched.tank_id = None; sched.updated_at = now
    work = session.query(MaintenanceWorkOrder).filter(MaintenanceWorkOrder.tank_id == tank_id).all()
    for wo in work:
        wo.tank_name = wo.tank_name or tank_name
        wo.asset_name = wo.asset_name or tank_name
        wo.tank_id = None
        if wo.status in {"OPEN", "ASSIGNED", "IN PROGRESS", "OVERDUE"}:
            wo.status = "CANCELLED - TANK REMOVED"
            wo.notes = ((wo.notes or "") + "\nAutomatically cancelled because the associated tank was removed.").strip()
        wo.updated_at = now
    session.add(Audit(employee_id=actor_employee_id, action="TANK_MAINTENANCE_RETIRED", details=f"Retired {len(schedules)} recurring schedules and preserved {len(work)} work-order history records for removed tank {tank_name}."))


class MaintenanceScheduler:
    def __init__(self, interval_seconds: int = 60):
        self.interval_seconds = max(30, int(interval_seconds))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _run(self):
        while not self._stop.is_set():
            try:
                reconcile_maintenance(horizon_hours=0)
            except Exception as exc:
                _LOG.warning("Maintenance scheduler reconciliation failed: %s", exc)
            self._stop.wait(self.interval_seconds)

    def start(self):
        if self._thread and self._thread.is_alive():
            return self
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="DPN-MaintenanceScheduler", daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread and self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)


_scheduler: MaintenanceScheduler | None = None


def start_maintenance_scheduler() -> MaintenanceScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = MaintenanceScheduler()
    return _scheduler.start()


def stop_maintenance_scheduler():
    global _scheduler
    if _scheduler is not None:
        _scheduler.stop(); _scheduler = None
