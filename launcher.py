"""Windows-safe application entry point for DPN Aqua Labs."""
import os
import sys
import traceback
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG = logging.getLogger("dpn_aqua_labs")

def _log_path():
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DPN Aqua Labs"
    base.mkdir(parents=True, exist_ok=True)
    return base / "startup.log"


def _configure_logging():
    """Keep a small rotating diagnostic log without exposing it in the UI."""
    if _LOG.handlers:
        return
    path = _log_path().with_name("runtime.log")
    handler = RotatingFileHandler(path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    handler.setLevel(logging.DEBUG)
    _LOG.setLevel(logging.DEBUG)
    _LOG.addHandler(handler)
    _LOG.propagate = False

def _normalize_hub_network_config():
    """Self-heal v2.8 Hub configs that pointed the Hub at its LAN IP."""
    try:
        import json
        cfg_path=Path.home()/'.dpn_aqua_labs'/'config.json'
        if not cfg_path.exists(): return
        cfg=json.loads(cfg_path.read_text(encoding='utf-8'))
        net=cfg.get('network',{})
        if (cfg.get('hub',{}).get('is_hub') or net.get('node_role')=='Store Hub') and net.get('mode')=='network' and net.get('host') not in {'127.0.0.1','localhost'}:
            net['host']='127.0.0.1'
            cfg_path.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
    except Exception as exc:
        _LOG.debug("Hub network config normalization skipped", exc_info=exc)

def _builtin_hub_settings():
    try:
        from app.config import load, save
        from app.secrets import load_database_secret
        cfg=load(); net=cfg.get("network",{})
        if net.get("mode") != "embedded_hub": return None
        # An upgraded Hub may still be labeled Register from an older pairing
        # build. Normalize the identity before the Hub server starts so the same
        # durable node appears in Live Store Network on every launch.
        changed=False
        if str(net.get("node_role") or "") != "Store Hub":
            net["node_role"]="Store Hub"; changed=True
        if not str(net.get("node_name") or "").strip():
            net["node_name"]=os.environ.get("COMPUTERNAME") or "DPN Store Hub"; changed=True
        # v2.11.3: assign the Hub's durable terminal identity BEFORE the Hub
        # server is constructed. Older upgrades could start the RPC service with
        # an empty node_id; refresh_hub_presence() then correctly returned no Hub.
        if not str(net.get("node_id") or "").strip():
            import socket, uuid
            host=(os.environ.get("COMPUTERNAME") or socket.gethostname() or "HUB").upper()
            safe="".join(ch for ch in host if ch.isalnum() or ch in "-_")[:24] or "HUB"
            net["node_id"]=f"HUB-{safe}-{uuid.uuid4().hex[:12].upper()}"
            changed=True
        cfg.setdefault("hub", {})["is_hub"] = True
        if changed:
            try: save(cfg)
            except Exception as exc: _LOG.debug("Could not persist normalized Hub identity", exc_info=exc)
        sec=load_database_secret(); key=str(sec.get("password") or net.get("hub_key") or "")
        if not key:return None
        return net,key
    except Exception as exc:
        _LOG.debug("Built-in Hub settings unavailable", exc_info=exc)
        return None

def _hub_identity(net):
    return {
        "node_id": str(net.get("node_id") or ""),
        "node_name": str(net.get("node_name") or os.environ.get("COMPUTERNAME") or "DPN Store Hub"),
        "node_role": "Store Hub",
        "computer_name": os.environ.get("COMPUTERNAME") or str(net.get("node_name") or "DPN Store Hub"),
        "state": "ACTIVE",
        "ip_address": "127.0.0.1",
    }

def _ensure_builtin_hub():
    settings=_builtin_hub_settings()
    if not settings:return None
    net,key=settings
    from app.remote_sqlite import test_connection,start_server_thread
    host="127.0.0.1";port=int(net.get("port") or 47822)
    try:
        test_connection(host,port,key,timeout=0.7);return None
    except Exception:
        from app.db import DB, init_db
        # Build/upgrade the authoritative Hub schema before accepting the first
        # terminal heartbeat. This prevents a newly configured Hub from losing
        # its first presence records during startup.
        init_db()
        return start_server_thread(DB,key,"0.0.0.0",port,hub_identity=_hub_identity(net))

def _ensure_mobile_api():
    """Run the mobile API on Hub installs, whether the RPC Hub is in-process or external."""
    settings=_builtin_hub_settings()
    if not settings:return None
    try:
        import socket as _socket
        with _socket.create_connection(("127.0.0.1",47823),timeout=0.35):
            return None
    except Exception:
        from app.mobile_api import start_mobile_server_thread
        return start_mobile_server_thread("0.0.0.0",47823)

def _run_builtin_hub_server():
    settings=_builtin_hub_settings()
    if not settings:
        raise RuntimeError("This computer is not configured as a built-in DPN Store Hub.")
    net,key=settings
    # The Hub owns production housekeeping. Initialize schema before opening the
    # RPC listener, then keep recurring maintenance generation alive even when
    # no cashier/manager UI is open.
    from app.db import DB, init_db
    from app.maintenance_scheduler import start_maintenance_scheduler, stop_maintenance_scheduler
    from app.remote_sqlite import run_server
    init_db()
    start_maintenance_scheduler()
    from app.mobile_api import start_mobile_server_thread
    _mobile_api = start_mobile_server_thread("0.0.0.0",47823)
    try:
        run_server(DB,key,"0.0.0.0",int(net.get("port") or 47822),hub_identity=_hub_identity(net))
    finally:
        stop_maintenance_scheduler()
    return 0

def _migrate_embedded_pairing_secret():
    """Repair older paired clients that stored the Hub key in config.json.

    This runs before app.db is imported so the normal remote engine and the
    application-level heartbeat service both see the same protected key.
    """
    try:
        from app.config import load, save
        from app.secrets import load_database_secret, save_database_secret
        cfg=load(); net=cfg.get("network",{})
        if str(net.get("mode") or "") not in {"embedded_hub","embedded_client"}:
            return
        sec=load_database_secret(); current=str(sec.get("password") or "")
        legacy=str(net.get("password") or net.get("hub_key") or "")
        if not current and legacy:
            save_database_secret("embedded",legacy)
            current=legacy
        if current and "password" in net:
            net.pop("password",None); save(cfg)
    except Exception as exc:
        _LOG.debug("Embedded pairing secret migration skipped", exc_info=exc)

def main():
    try:
        _configure_logging()
    except Exception:
        # Startup must not fail solely because the diagnostic log cannot open.
        if not _LOG.handlers:
            _LOG.addHandler(logging.NullHandler())
    _normalize_hub_network_config()
    _migrate_embedded_pairing_secret()
    if "--hub-server" in sys.argv:
        try:return _run_builtin_hub_server()
        except Exception:
            try:_log_path().write_text(traceback.format_exc(),encoding="utf-8")
            except Exception as exc:_LOG.debug("Could not write hub startup log", exc_info=exc)
            return 92
    # Build-time/runtime smoke test. This is intentionally lightweight: if the
    # packaged Python runtime or Qt dependencies cannot load, the process exits
    # non-zero before a release is accepted by build_windows.bat.
    if "--runtime-smoke-test" in sys.argv:
        os.environ["DPN_FORCE_LOCAL_DATABASE"]="1"
        try:
            import sqlalchemy  # noqa: F401
            import reportlab  # noqa: F401
            import cryptography  # noqa: F401
            import paho.mqtt.client  # noqa: F401
            import psycopg  # noqa: F401
            from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401
            from app import db  # noqa: F401
            return 0
        except Exception:
            try:
                _log_path().write_text(traceback.format_exc(), encoding="utf-8")
            except Exception:
                pass
            return 91

    try:
        _hub_thread=_ensure_builtin_hub()
        _mobile_api_thread=_ensure_mobile_api()
        from app.db import init_db
        from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
        from app.main import FirstRunAdmin, Login, Main

        init_db()
        app = QApplication(sys.argv)
        # Run maintenance generation on a standalone store, or when this GUI
        # process had to start the built-in Hub itself. If an already-running
        # external Hub service was detected, that service owns the scheduler.
        from app.config import load as load_config
        from app.maintenance_scheduler import start_maintenance_scheduler, stop_maintenance_scheduler
        _network_mode = str(load_config().get("network", {}).get("mode") or "local")
        _maintenance_scheduler = None
        if _network_mode == "local" or (_network_mode == "embedded_hub" and _hub_thread is not None):
            _maintenance_scheduler = start_maintenance_scheduler()
            app.aboutToQuit.connect(stop_maintenance_scheduler)
        # Fresh installs no longer receive sample employees or published default
        # PINs. Create the first real owner account before the normal login flow.
        from app.db import Session, Employee, Audit
        from app.auth import set_employee_pin
        with Session() as s:
            needs_owner = s.query(Employee).count() == 0
        if needs_owner:
            setup = FirstRunAdmin()
            if setup.exec() != QDialog.Accepted or not setup.account:
                return 0
            username, name, pin = setup.account
            with Session() as s:
                if s.query(Employee).filter_by(username=username).first():
                    QMessageBox.critical(None, "Owner Account", "That username already exists.")
                    return 1
                owner=Employee(username=username,name=name,pin="",role="Owner / Executive",active=True);set_employee_pin(owner,pin)
                s.add(owner); s.flush()
                s.add(Audit(employee_id=owner.id, action="FIRST_RUN_OWNER_CREATE", details="Created initial Owner / Executive account"))
                s.commit()
        # Terminal presence belongs to the application process, not a user session.
        # Keep it alive even while the sign-in dialog is displayed.
        from app.presence import start_terminal_presence, set_presence_user, stop_terminal_presence, force_presence_now
        _presence = start_terminal_presence("")
        # Publish once synchronously so Live Store Network cannot open before
        # this workstation has registered itself. The background service then
        # continues normal heartbeats.
        force_presence_now("")
        app.aboutToQuit.connect(stop_terminal_presence)
        # v2.10.8 consolidated application-level Store Hub command dispatcher. It exists
        # before Login.exec(), so remote restart/disable/identity commands keep
        # working even while no employee is signed in.
        from PySide6.QtCore import QTimer
        from app.modern_ui_v2108 import dispatch_application_commands
        _command_timer = QTimer(app)
        _command_timer.timeout.connect(lambda: dispatch_application_commands(app))
        _command_timer.start(700)
        app._dpn_command_timer = _command_timer
        icon_path = Path(__file__).resolve().parent / "assets" / "dpn_aqua_labs.ico"
        if icon_path.exists():
            from PySide6.QtGui import QIcon
            app.setWindowIcon(QIcon(str(icon_path)))
        q = Login()
        if q.exec() != QDialog.Accepted:
            return 0
        set_presence_user(q.emp.name)
        force_presence_now(q.emp.name)
        m = Main(q.emp)
        app._dpn_main_window = m
        m.show()
        return app.exec()
    except Exception:
        error = traceback.format_exc()
        try:
            _log_path().write_text(error, encoding="utf-8")
        except Exception:
            pass
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(
                None,
                "DPN Aqua Labs - Startup Error",
                "DPN Aqua Labs could not start.\n\n"
                f"A startup log was saved to:\n{_log_path()}\n\n"
                "The application will now close."
            )
        except Exception:
            pass
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
