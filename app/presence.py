"""Application-level DPN Store Network terminal presence + command service.

v2.11.3 keeps terminal presence independent from employee login and extends the
existing encrypted Hub heartbeat with terminal state, latency and queued remote
management commands.  The background thread never touches Qt widgets; GUI work is
handed to the active Main window through ``pop_presence_commands()``.
"""
from __future__ import annotations
import logging
import json

import os
import socket
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import func

from .config import load as load_config, save as save_config
from .db import Session, StoreNode



_LOG = logging.getLogger(__name__)

BUILTIN_APP_VERSION = "2.21.7"

def runtime_app_version() -> str:
    """Return a version even inside a frozen Windows build where VERSION is not beside app/."""
    candidates = [
        Path(__file__).resolve().parents[1] / "VERSION",
        Path(getattr(__import__("sys"), "_MEIPASS", "")) / "VERSION" if getattr(__import__("sys"), "_MEIPASS", None) else None,
        Path(__import__("sys").executable).resolve().parent / "VERSION",
    ]
    for vf in candidates:
        if vf is None: continue
        try:
            value=vf.read_text(encoding="utf-8").strip()
            if value:return value
        except Exception as exc:
            _LOG.debug("Version candidate unavailable: %s", vf, exc_info=exc)
    return BUILTIN_APP_VERSION


PRESENCE_CACHE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DPN Aqua Labs" / "terminal_presence_cache.json"


def _read_presence_cache() -> list[dict]:
    """Read the last known terminal registry from this workstation.

    This is deliberately only operational presence metadata (terminal name, state,
    last-seen time, etc.); it contains no credentials.  It prevents an upgraded
    workstation from presenting a totally blank Store Network screen while a Hub
    reconnect or schema repair is in progress.
    """
    try:
        if not PRESENCE_CACHE.exists():
            return []
        data = json.loads(PRESENCE_CACHE.read_text(encoding="utf-8"))
        rows = data.get("terminals") if isinstance(data, dict) else []
        return [dict(x) for x in (rows or []) if isinstance(x, dict) and str(x.get("node_id") or "").strip()]
    except Exception:
        return []


def cache_terminal_presence(terminals) -> None:
    """Merge terminal snapshots into a small crash-safe local cache."""
    try:
        current = {str(x.get("node_id") or ""): dict(x) for x in _read_presence_cache() if str(x.get("node_id") or "")}
        for row in terminals or []:
            if not isinstance(row, dict):
                continue
            nid = str(row.get("node_id") or "").strip()
            if not nid:
                continue
            base = current.setdefault(nid, {})
            base.update({k: v for k, v in row.items() if k != "_local_fallback"})
            base["node_id"] = nid
        # Bound cache growth while preserving the newest terminal records.
        rows = list(current.values())
        rows.sort(key=lambda x: float(x.get("last_seen_epoch") or 0), reverse=True)
        PRESENCE_CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PRESENCE_CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"updated_epoch": time.time(), "terminals": rows[:250]}, indent=2), encoding="utf-8")
        tmp.replace(PRESENCE_CACHE)
    except Exception as exc:
        _LOG.debug("Terminal presence cache write failed", exc_info=exc)


def cached_terminal_presence() -> list[dict]:
    return _read_presence_cache()

def forget_cached_terminal(node_id: str) -> None:
    """Remove one terminal from the local degraded-mode cache."""
    try:
        node_id=str(node_id or "").strip()
        rows=[x for x in _read_presence_cache() if str(x.get("node_id") or "") != node_id]
        PRESENCE_CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp=PRESENCE_CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"updated_epoch": time.time(), "terminals": rows}, indent=2), encoding="utf-8")
        tmp.replace(PRESENCE_CACHE)
    except Exception as exc:
        _LOG.debug("Terminal presence cache delete failed", exc_info=exc)
def ensure_terminal_identity() -> dict:
    """Guarantee this physical workstation has a persistent unique identity."""
    cfg = load_config()
    net = cfg.setdefault("network", {})
    changed = False
    node_id = str(net.get("node_id") or "").strip()
    if not node_id:
        host = (os.environ.get("COMPUTERNAME") or socket.gethostname() or "TERM").strip()
        safe_host = "".join(ch for ch in host.upper() if ch.isalnum() or ch in "-_")[:24] or "TERM"
        node_id = f"TERM-{safe_host}-{uuid.uuid4().hex[:12].upper()}"
        net["node_id"] = node_id
        changed = True
    if not str(net.get("node_name") or "").strip():
        net["node_name"] = os.environ.get("COMPUTERNAME") or socket.gethostname() or "POS Terminal"
        changed = True
    if not str(net.get("node_role") or "").strip():
        net["node_role"] = "Store Hub" if net.get("mode") == "embedded_hub" else "Register"
        changed = True
    if "terminal_disabled" not in net:
        net["terminal_disabled"] = False
        changed = True
    if changed:
        save_config(cfg)
    return net


def _hub_access(net: dict):
    from .secrets import load_database_secret
    secret = load_database_secret()
    key = str(secret.get("password") or net.get("hub_key") or net.get("password") or "")
    mode = str(net.get("mode") or "")
    host = "127.0.0.1" if mode == "embedded_hub" else str(net.get("host") or "127.0.0.1")
    port = int(net.get("port") or 47822)
    return mode, host, port, key


class TerminalPresenceService:
    def __init__(self, interval: float = 3.0):
        self.interval = max(2.0, float(interval))
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._user = ""
        self._signed_in_since_epoch = 0.0
        self._locked = False
        self._locked_by = ""
        self._locked_since_epoch = 0.0
        self._disabled = bool(ensure_terminal_identity().get("terminal_disabled", False))
        self._lock = threading.RLock()
        # Serialize heartbeat writes. The GUI can wake/stop the service while the
        # background heartbeat is active; two simultaneous first writes must not
        # race to create the same durable StoreNode identity.
        self._write_lock = threading.Lock()
        self._commands: list[dict] = []
        self._seen_command_ids: set[str] = set()
        self._last_latency_ms: float | None = None
        self.last_success: datetime | None = None
        self.last_error: str = ""
        self._last_logged_error: str = ""

    def set_user(self, name: str | None):
        name = str(name or "")
        with self._lock:
            if name and name != self._user:
                self._signed_in_since_epoch = time.time()
            elif not name:
                self._signed_in_since_epoch = 0.0
            self._user = name
        self._wake.set()

    def set_locked(self, locked: bool, locked_by: str = ""):
        locked = bool(locked)
        with self._lock:
            if locked and not self._locked:
                self._locked_since_epoch = time.time()
            if locked and locked_by:
                self._locked_by = str(locked_by)
            if not locked:
                self._locked_by = ""
                self._locked_since_epoch = 0.0
            self._locked = locked
        self._wake.set()

    def set_disabled(self, disabled: bool, persist: bool = True):
        disabled = bool(disabled)
        with self._lock:
            self._disabled = disabled
        if persist:
            try:
                cfg = load_config(); net = cfg.setdefault("network", {})
                net["terminal_disabled"] = disabled
                save_config(cfg)
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        self._wake.set()

    def is_disabled(self) -> bool:
        with self._lock:
            return bool(self._disabled)

    def _snapshot(self):
        with self._lock:
            user = self._user
            locked = self._locked
            locked_by = self._locked_by
            locked_since = self._locked_since_epoch
            disabled = self._disabled
            since = self._signed_in_since_epoch
            latency = self._last_latency_ms
        if disabled:
            state = "DISABLED"
        elif locked:
            state = "LOCKED"
        elif user:
            state = "ACTIVE"
        else:
            state = "SIGNED OUT"
        return user, locked, locked_by, locked_since, disabled, since, latency, state

    def _queue_commands(self, commands):
        if not commands:
            return
        with self._lock:
            for cmd in commands:
                cid = str(cmd.get("command_id") or "")
                if not cid or cid in self._seen_command_ids:
                    continue
                self._seen_command_ids.add(cid)
                self._commands.append(dict(cmd))
            # Bounded memory even on a workstation left running for months.
            if len(self._seen_command_ids) > 2000:
                keep = {str(c.get("command_id")) for c in self._commands[-250:]}
                self._seen_command_ids = keep

    def pop_commands(self) -> list[dict]:
        with self._lock:
            rows = list(self._commands)
            self._commands.clear()
        return rows

    def _write(self, active: bool = True):
        with self._write_lock:
            return self._write_once(active)

    def _write_once(self, active: bool = True):
        # Presence is application-level and must not depend on the DATABASE_MODE
        # constant captured at module-import time.  Store Hub/pairing can be
        # configured or repaired in-app, and standalone stores should still see
        # their own workstation in Terminal Command Center.
        net = ensure_terminal_identity()
        node_id = str(net.get("node_id") or "").strip()
        user, locked, locked_by, locked_since, disabled, signed_since, last_latency, state = self._snapshot()
        terminal = {
            "node_id": node_id,
            "node_name": net.get("node_name") or "POS Terminal",
            "node_role": net.get("node_role") or "Register",
            "computer_name": os.environ.get("COMPUTERNAME") or socket.gethostname(),
            "app_version": "",
            "last_user": user,
            "signed_in_since_epoch": float(signed_since or 0),
            "state": state,
            "locked": bool(locked),
            "locked_by": locked_by,
            "locked_since_epoch": float(locked_since or 0),
            "disabled": bool(disabled),
            "latency_ms": round(float(last_latency), 1) if last_latency is not None else None,
            "active": bool(active),
        }
        terminal["app_version"] = runtime_app_version()

        mode, host, port, key = _hub_access(net)
        rpc_error = None
        if mode in {"embedded_hub", "embedded_client"}:
            try:
                from .remote_sqlite import send_terminal_heartbeat
                if not key:
                    raise RuntimeError("Store Hub pairing key is missing")
                started = time.perf_counter()
                result = send_terminal_heartbeat(host, port, key, terminal, timeout=3)
                elapsed = max(0.0, (time.perf_counter() - started) * 1000.0)
                with self._lock:
                    self._last_latency_ms = elapsed
                if bool(result.get("retired")):
                    # Hub-side retirement is persistent. Disable locally so the
                    # workstation remains removed even across Hub/application restarts.
                    self.set_disabled(True, persist=True)
                self._queue_commands(result.get("commands") or [])
            except Exception as ex:
                rpc_error = ex

        # Persistent StoreNode history/fallback. Presence writes intentionally do
        # not bump StoreRevision, so they never trigger a whole-POS refresh storm.
        try:
            with Session() as s:
                s.info["skip_revision"] = True
                node = s.query(StoreNode).filter_by(node_id=node_id).first()
                if not node:
                    # The first heartbeat proposes the terminal identity. After
                    # registration the Hub owns name/type/location/notes so live
                    # heartbeats can never overwrite management edits.
                    max_order = s.query(func.max(StoreNode.sort_order)).scalar() or 0
                    node = StoreNode(
                        node_id=node_id, node_name=terminal["node_name"],
                        node_role=terminal["node_role"], sort_order=int(max_order)+10,
                    )
                    s.add(node)
                node.computer_name = terminal["computer_name"]
                node.app_version = terminal["app_version"]
                node.last_user = terminal["last_user"]
                node.state = terminal["state"]
                node.locked = bool(terminal["locked"])
                node.locked_by = terminal["locked_by"]
                node.locked_since_epoch = float(terminal["locked_since_epoch"] or 0)
                node.signed_in_since_epoch = float(terminal["signed_in_since_epoch"] or 0)
                node.disabled = bool(terminal["disabled"])
                node.latency_ms = float(terminal["latency_ms"]) if terminal.get("latency_ms") is not None else None
                node.last_seen = func.current_timestamp()
                node.active = bool(active)
                s.commit()
        except Exception:
            if rpc_error is not None:
                raise rpc_error
            raise
        cache_terminal_presence([{**terminal, "last_seen_epoch": time.time(), "active": bool(active)}])
        self.last_success = datetime.now()
        self.last_error = "" if rpc_error is None else str(rpc_error)
        if rpc_error is not None and self.last_error != self._last_logged_error:
            _LOG.warning("Terminal heartbeat RPC is degraded: %s", self.last_error)
            self._last_logged_error = self.last_error
        elif rpc_error is None:
            self._last_logged_error = ""

    def ack_command(self, command_id: str, status: str = "COMPLETED", result: str = ""):
        net = ensure_terminal_identity()
        mode, host, port, key = _hub_access(net)
        if mode not in {"embedded_hub", "embedded_client"} or not key:
            return False
        try:
            from .remote_sqlite import ack_terminal_command
            ack_terminal_command(host, port, key, net.get("node_id"), command_id, status, result, timeout=3)
            return True
        except Exception as ex:
            self.last_error = str(ex)
            return False

    def _run(self):
        while not self._stop.is_set():
            try:
                self._write(True)
            except Exception as ex:
                self.last_error = str(ex)
                if self.last_error != self._last_logged_error:
                    _LOG.warning("Terminal presence update failed: %s", self.last_error)
                    self._last_logged_error = self.last_error
            self._wake.wait(self.interval)
            self._wake.clear()

    def start(self):
        if self._thread and self._thread.is_alive():
            return self
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="DPN-TerminalPresence", daemon=True)
        self._thread.start()
        return self

    def stop(self, mark_offline: bool = True):
        self._stop.set(); self._wake.set()
        t = self._thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=1.5)
        if mark_offline:
            try:
                self._write(False)
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


_service: TerminalPresenceService | None = None


def start_terminal_presence(user: str = "") -> TerminalPresenceService:
    global _service
    ensure_terminal_identity()
    if _service is None:
        _service = TerminalPresenceService()
    _service.set_user(user)
    _service.start()
    return _service


def get_terminal_presence_service() -> TerminalPresenceService | None:
    return _service


def set_presence_user(user: str = ""):
    # Self-heal a missing application-level service instead of silently losing
    # signed-in user/status updates.
    service = _service or start_terminal_presence(user)
    service.set_user(user)


def set_presence_locked(locked: bool, locked_by: str = ""):
    service = _service or start_terminal_presence("")
    service.set_locked(locked, locked_by)


def set_presence_disabled(disabled: bool):
    service = _service or start_terminal_presence("")
    service.set_disabled(disabled, True)


def is_presence_disabled() -> bool:
    if _service is not None:
        return _service.is_disabled()
    try:
        return bool(ensure_terminal_identity().get("terminal_disabled", False))
    except Exception:
        return False


def pop_presence_commands() -> list[dict]:
    return _service.pop_commands() if _service is not None else []


def ack_presence_command(command_id: str, status: str = "COMPLETED", result: str = "") -> bool:
    return bool(_service and _service.ack_command(command_id, status, result))


def wake_terminal_presence():
    service = _service or start_terminal_presence("")
    service._wake.set()


def force_presence_now(user: str | None = None) -> tuple[bool, str]:
    """Synchronously publish this workstation once, used at startup/login/repair.

    The normal service remains asynchronous; this method is only for transition
    points where the UI must not open before its own terminal has been registered.
    """
    service = _service or start_terminal_presence(user or "")
    if user is not None:
        service.set_user(user)
    try:
        service._write(True)
        return True, service.last_error
    except Exception as ex:
        service.last_error = str(ex)
        # Cache a local record even when both Hub RPC and ORM persistence are
        # temporarily unavailable. The command center can still render itself.
        try:
            cache_terminal_presence([local_terminal_snapshot()])
        except Exception:
            pass
        return False, service.last_error


def local_terminal_snapshot() -> dict:
    """Return this process's current terminal state for UI fallback/diagnostics."""
    net=ensure_terminal_identity();service=_service
    user=locked_by="";locked=disabled=False;signed_since=locked_since=0.0;latency=None;state="SIGNED OUT"
    if service is not None:
        user,locked,locked_by,locked_since,disabled,signed_since,latency,state=service._snapshot()
    version=runtime_app_version()
    return {
        "node_id":str(net.get("node_id") or ""),"node_name":str(net.get("node_name") or "POS Terminal"),
        "node_role":str(net.get("node_role") or "Register"),"computer_name":os.environ.get("COMPUTERNAME") or socket.gethostname(),
        "app_version":version,"last_user":user,"state":state,"locked":bool(locked),"locked_by":locked_by,
        "locked_since_epoch":float(locked_since or 0),"signed_in_since_epoch":float(signed_since or 0),"disabled":bool(disabled),
        "latency_ms":latency,"active":True,"last_seen_epoch":time.time(),"_local_fallback":True,
    }


def stop_terminal_presence():
    global _service
    if _service is not None:
        _service.stop(True)
        _service = None
