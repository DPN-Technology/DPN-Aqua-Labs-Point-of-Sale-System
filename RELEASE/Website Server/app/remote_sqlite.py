"""DPN Aqua Labs built-in Store Hub transport.

Provides a small encrypted DB-API proxy so existing SQLAlchemy ORM code can use
one authoritative SQLite database on the Store Hub without requiring PostgreSQL.
All SQL executes on the Hub; client workstations never open the database file.
"""
from __future__ import annotations
import logging
import base64, json, socket, socketserver, sqlite3, struct, threading, uuid, time, datetime
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken


_LOG = logging.getLogger(__name__)
DEFAULT_PORT = 47822
MAX_FRAME = 64 * 1024 * 1024


def _pack_value(v):
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"__dpn_bytes__": base64.b64encode(bytes(v)).decode("ascii")}
    if isinstance(v, tuple):
        return {"__dpn_tuple__": [_pack_value(x) for x in v]}
    if isinstance(v, list):
        return [_pack_value(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _pack_value(x) for k, x in v.items()}
    return v


def _unpack_value(v):
    if isinstance(v, dict):
        if set(v) == {"__dpn_bytes__"}:
            return base64.b64decode(v["__dpn_bytes__"])
        if set(v) == {"__dpn_tuple__"}:
            return tuple(_unpack_value(x) for x in v["__dpn_tuple__"])
        return {k: _unpack_value(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_unpack_value(x) for x in v]
    return v


def _recv_exact(sock, n):
    out = bytearray()
    while len(out) < n:
        chunk = sock.recv(n - len(out))
        if not chunk:
            raise ConnectionError("Store Hub connection closed unexpectedly")
        out.extend(chunk)
    return bytes(out)


def _send(sock, fernet, obj):
    raw = json.dumps(_pack_value(obj), separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    enc = fernet.encrypt(raw)
    sock.sendall(struct.pack("!I", len(enc)) + enc)


def _recv(sock, fernet):
    size = struct.unpack("!I", _recv_exact(sock, 4))[0]
    if size <= 0 or size > MAX_FRAME:
        raise ConnectionError("Invalid Store Hub message size")
    enc = _recv_exact(sock, size)
    raw = fernet.decrypt(enc)
    return _unpack_value(json.loads(raw.decode("utf-8")))


def normalize_key(key: str | bytes) -> bytes:
    if isinstance(key, str):
        key = key.encode("ascii")
    # Fernet keys are urlsafe base64 encoded 32 byte values.
    Fernet(key)  # validates
    return key


def generate_key() -> str:
    return Fernet.generate_key().decode("ascii")


class _HubState:
    def __init__(self, db_path: str | Path, key: str | bytes, hub_identity: dict | None = None):
        self.db_path = str(db_path)
        self.fernet = Fernet(normalize_key(key))
        self.connections: dict[str, sqlite3.Connection] = {}
        self.locks: dict[str, threading.RLock] = {}
        self.guard = threading.RLock()
        # v2.10.4: live terminal presence belongs to the Hub transport itself.
        # This avoids ORM/session refresh dependencies for ONLINE/OFFLINE status.
        self.presence: dict[str, dict] = {}
        self.presence_guard = threading.RLock()
        # v2.10.8: encrypted terminal command broker. Commands are delivered
        # through the same authenticated heartbeat channel already used for
        # presence, so no extra service/port is required.
        self.commands: dict[str, list[dict]] = {}
        self.command_history: list[dict] = []
        self.command_guard = threading.RLock()
        self.hub_identity = dict(hub_identity or {})
        if self.hub_identity:
            try:
                self.refresh_hub_presence()
            except Exception as exc:
                _LOG.warning("Could not bootstrap Store Hub terminal identity: %s", exc)

    def refresh_hub_presence(self):
        """Keep the Store Hub itself present even when no GUI employee is signed in.

        The dedicated ``--hub-server`` process used to own the database but not
        publish a terminal heartbeat, which could leave Live Store Network blank
        on upgraded installations.  The Hub service now continuously owns the same
        durable node identity as the Hub workstation.
        """
        if not self.hub_identity:
            return None
        node_id = str(self.hub_identity.get("node_id") or "").strip()
        if not node_id:
            return None
        try:
            vf = Path(__file__).resolve().parents[1] / "VERSION"
            version = vf.read_text(encoding="utf-8").strip() if vf.exists() else ""
        except Exception:
            version = ""
        payload = {
            "node_id": node_id,
            "node_name": str(self.hub_identity.get("node_name") or socket.gethostname() or "DPN Store Hub"),
            "node_role": "Store Hub",
            "computer_name": str(self.hub_identity.get("computer_name") or socket.gethostname() or ""),
            "app_version": version,
            "last_user": str(self.hub_identity.get("last_user") or ""),
            "state": str(self.hub_identity.get("state") or "ACTIVE"),
            "locked": False,
            "locked_by": "",
            "locked_since_epoch": 0.0,
            "signed_in_since_epoch": 0.0,
            "disabled": False,
            "latency_ms": 0.0,
            "active": True,
            "last_seen_epoch": time.time(),
            "ip_address": str(self.hub_identity.get("ip_address") or "127.0.0.1"),
        }
        with self.presence_guard:
            existing = dict(self.presence.get(node_id) or {})
            # A live GUI heartbeat may provide the signed-in employee/lock state.
            # Preserve those runtime fields while the service guarantees liveness.
            for key in ("last_user", "state", "locked", "locked_by", "locked_since_epoch", "signed_in_since_epoch", "disabled", "latency_ms"):
                if existing.get(key) not in (None, ""):
                    payload[key] = existing.get(key)
            self.presence[node_id] = payload
        self.persist_terminal(payload)
        return payload

    def open(self):
        cid = uuid.uuid4().hex
        conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        with self.guard:
            self.connections[cid] = conn
            self.locks[cid] = threading.RLock()
        return cid

    def get(self, cid):
        with self.guard:
            conn = self.connections.get(cid); lock = self.locks.get(cid)
        if conn is None or lock is None:
            raise sqlite3.OperationalError("Store Hub database session expired")
        return conn, lock

    def close(self, cid):
        with self.guard:
            conn = self.connections.pop(cid, None); self.locks.pop(cid, None)
        if conn is not None:
            try: conn.close()
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

    def _registry_columns(self, conn):
        try:
            return {str(r[1]) for r in conn.execute("PRAGMA table_info(store_nodes)").fetchall()}
        except Exception:
            return set()

    def persist_terminal(self, payload: dict):
        """Persist every heartbeat in the Hub database itself.

        This is independent from client ORM sessions, so the Terminal Command
        Center still has a durable registry even if its in-memory presence map or
        GUI process restarts. Hub-owned name/type/location/notes are preserved.
        """
        node_id=str(payload.get("node_id") or "").strip()
        if not node_id:return
        conn=sqlite3.connect(self.db_path,timeout=30)
        try:
            conn.execute("PRAGMA busy_timeout=30000")
            cols=self._registry_columns(conn)
            if not cols or "node_id" not in cols:return
            existing=conn.execute("SELECT id,node_name,node_role" + (",sort_order" if "sort_order" in cols else "") + " FROM store_nodes WHERE node_id=?",(node_id,)).fetchone()
            runtime={
                "computer_name":str(payload.get("computer_name") or ""),
                "app_version":str(payload.get("app_version") or ""),
                "last_user":str(payload.get("last_user") or ""),
                "active":1 if payload.get("active",True) else 0,
                "ip_address":str(payload.get("ip_address") or ""),
                "state":str(payload.get("state") or "SIGNED OUT"),
                "locked":1 if payload.get("locked") else 0,
                "locked_by":str(payload.get("locked_by") or ""),
                "locked_since_epoch":float(payload.get("locked_since_epoch") or 0),
                "signed_in_since_epoch":float(payload.get("signed_in_since_epoch") or 0),
                "disabled":1 if payload.get("disabled") else 0,
                "latency_ms":payload.get("latency_ms"),
            }
            runtime={k:v for k,v in runtime.items() if k in cols}
            now_text=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
            if "last_seen" in cols:runtime["last_seen"]=now_text
            if existing:
                # Identity fields are controlled by the Hub after first registration.
                if (not str(existing[1] or "").strip()) and "node_name" in cols:
                    runtime["node_name"]=str(payload.get("node_name") or "POS Terminal")
                if (not str(existing[2] or "").strip()) and "node_role" in cols:
                    runtime["node_role"]=str(payload.get("node_role") or "Register")
                if runtime:
                    sql="UPDATE store_nodes SET "+",".join(f"{k}=?" for k in runtime)+" WHERE node_id=?"
                    conn.execute(sql,tuple(runtime.values())+(node_id,))
            else:
                values={
                    "node_id":node_id,
                    "node_name":str(payload.get("node_name") or "POS Terminal"),
                    "node_role":str(payload.get("node_role") or "Register"),
                    # These are Hub-owned management fields. SQLAlchemy creates
                    # them NOT NULL on a fresh database, so the direct heartbeat
                    # insert must explicitly provide their initial empty values.
                    "location":"",
                    "department":"",
                    "asset_tag":"",
                    "station":"",
                    "assigned_to":"",
                    "notes":"",
                    "retired":0,
                    "retired_at":None,
                    "retired_by":"",
                    **runtime,
                }
                if "sort_order" in cols:
                    try:values["sort_order"]=int(conn.execute("SELECT COALESCE(MAX(sort_order),0)+10 FROM store_nodes").fetchone()[0] or 10)
                    except Exception:values["sort_order"]=10
                values={k:v for k,v in values.items() if k in cols}
                sql="INSERT INTO store_nodes ("+",".join(values)+") VALUES ("+",".join("?" for _ in values)+")"
                conn.execute(sql,tuple(values.values()))
            conn.commit()
        finally:
            conn.close()

    def durable_presence(self):
        conn=sqlite3.connect(self.db_path,timeout=10)
        conn.row_factory=sqlite3.Row
        try:
            cols=self._registry_columns(conn)
            if not cols or "node_id" not in cols:return []
            wanted=[x for x in ["node_id","node_name","node_role","computer_name","ip_address","location","department","asset_tag","station","assigned_to","notes","app_version","last_user","state","locked","locked_by","locked_since_epoch","signed_in_since_epoch","disabled","latency_ms","sort_order","retired","retired_at","retired_by","last_seen","active"] if x in cols]
            order="sort_order, node_name, computer_name, node_id" if "sort_order" in cols else "node_name, computer_name, node_id"
            rows=conn.execute("SELECT "+",".join(wanted)+" FROM store_nodes ORDER BY "+order).fetchall()
            out=[]
            for row in rows:
                item={k:row[k] for k in wanted}
                seen=item.pop("last_seen",None)
                if seen:
                    try:
                        dt=datetime.datetime.fromisoformat(str(seen));item["last_seen_epoch"]=dt.timestamp()
                    except Exception:item["last_seen_epoch"]=0
                else:item["last_seen_epoch"]=0
                for b in ("active","locked","disabled","retired"):
                    if b in item:item[b]=bool(item[b])
                out.append(item)
            return out
        finally:
            conn.close()

    def update_terminal_registry(self, node_id: str, fields: dict):
        allowed={"node_name","node_role","location","department","asset_tag","station","assigned_to","notes","sort_order","retired","retired_at","retired_by"}
        values={k:v for k,v in dict(fields or {}).items() if k in allowed}
        if not values:return False
        conn=sqlite3.connect(self.db_path,timeout=10)
        try:
            cols=self._registry_columns(conn);values={k:v for k,v in values.items() if k in cols}
            if not values:return False
            sql="UPDATE store_nodes SET "+",".join(f"{k}=?" for k in values)+" WHERE node_id=?"
            cur=conn.execute(sql,tuple(values.values())+(str(node_id),));conn.commit();return bool(cur.rowcount)
        finally:conn.close()

    def terminal_registry_status(self, node_id: str):
        conn=sqlite3.connect(self.db_path,timeout=10)
        conn.row_factory=sqlite3.Row
        try:
            cols=self._registry_columns(conn)
            if not cols or "node_id" not in cols:return {}
            wanted=[x for x in ["node_id","node_name","node_role","retired","retired_at","retired_by","disabled"] if x in cols]
            row=conn.execute("SELECT "+",".join(wanted)+" FROM store_nodes WHERE node_id=?",(str(node_id),)).fetchone()
            if not row:return {}
            item={k:row[k] for k in wanted}
            for b in ("retired","disabled"):
                if b in item:item[b]=bool(item[b])
            return item
        finally:conn.close()

    def forget_terminal_registry(self, node_id: str):
        conn=sqlite3.connect(self.db_path,timeout=10)
        try:
            try:conn.execute("DELETE FROM store_nodes WHERE node_id=?",(str(node_id),));conn.commit()
            except sqlite3.OperationalError:pass
        finally:conn.close()


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        # v2.9.9: keep the encrypted TCP channel open for the lifetime of the
        # DB-API connection.  Older releases opened a new TCP connection for
        # every SQL statement, which made remote workstations unusably slow.
        state: _HubState = self.server.state
        try:
            self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.request.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        owned_cids = set()
        while True:
            try:
                req = _recv(self.request, state.fernet)
                op = req.get("op")
                if op == "ping":
                    _send(self.request, state.fernet, {
                        "ok": True, "service": "DPN Store Hub", "protocol": 3,
                        "persistent": True, "terminal_commands": True,
                    })
                    continue
                if op == "connect":
                    cid = state.open(); owned_cids.add(cid)
                    _send(self.request, state.fernet, {"ok": True, "cid": cid, "protocol": 2})
                    continue
                if op == "heartbeat":
                    payload = dict(req.get("terminal") or {})
                    node_id = str(payload.get("node_id") or "").strip()
                    if not node_id:
                        raise sqlite3.OperationalError("Terminal heartbeat missing node_id")
                    now = time.time()
                    payload["node_id"] = node_id
                    payload["last_seen_epoch"] = now
                    payload["active"] = bool(payload.get("active", True))
                    # The Hub records the peer address itself; clients cannot spoof
                    # the IP shown in Terminal Command Center.
                    try:
                        payload["ip_address"] = str(self.client_address[0])
                    except Exception:
                        payload["ip_address"] = ""
                    with state.presence_guard:
                        state.presence[node_id] = payload
                    try:
                        state.persist_terminal(payload)
                    except Exception as exc:
                        _LOG.warning("Could not persist terminal heartbeat %s: %s", node_id, exc)
                    registry_status = {}
                    try:
                        registry_status = state.terminal_registry_status(node_id)
                    except Exception as exc:
                        _LOG.debug("Could not read terminal registry status", exc_info=exc)
                    retired = bool(registry_status.get("retired"))
                    if retired:
                        # A retired terminal is intentionally removed from the active fleet.
                        # Keep the durable tombstone and tell the workstation to disable
                        # itself so a later heartbeat cannot silently resurrect it.
                        with state.presence_guard:
                            state.presence.pop(node_id, None)
                    with state.command_guard:
                        pending = []
                        kept = []
                        for cmd in state.commands.get(node_id, []):
                            expires = float(cmd.get("expires_epoch") or 0)
                            if expires and expires < now:
                                expired = dict(cmd); expired["status"] = "EXPIRED"; expired["completed_epoch"] = now
                                state.command_history.append(expired)
                                continue
                            kept.append(cmd); pending.append(dict(cmd))
                        state.commands[node_id] = kept
                        state.command_history = state.command_history[-250:]
                    _send(self.request, state.fernet, {
                        "ok": True, "server_time": now, "commands": pending,
                        "retired": retired, "registry": registry_status,
                    })
                    continue
                if op == "list_presence":
                    now = time.time()
                    include_retired = bool(req.get("include_retired", False))
                    # The Store Hub service itself is a first-class network node.
                    # Refreshing it here guarantees every Live Store Network query
                    # contains the Hub even before the GUI heartbeat starts.
                    try:
                        state.refresh_hub_presence()
                    except Exception as exc:
                        _LOG.warning("Could not refresh Hub service presence: %s", exc)
                    # Start with durable Hub database records so the command center
                    # never goes blank just because the Hub service/GUI restarted.
                    durable={str(r.get("node_id") or ""):dict(r) for r in state.durable_presence() if r.get("node_id")}
                    with state.presence_guard:
                        live = {str(k):dict(v) for k,v in state.presence.items()}
                    for node_id, heartbeat in live.items():
                        base=durable.setdefault(node_id,{})
                        # Runtime fields come from the live heartbeat; Hub-managed
                        # identity/location/notes remain authoritative when present.
                        managed={k:base.get(k) for k in ("node_name","node_role","location","department","asset_tag","station","assigned_to","notes","sort_order","retired","retired_at","retired_by") if base.get(k) not in (None,"")}
                        base.update(heartbeat);base.update(managed)
                    rows=list(durable.values())
                    if not include_retired:
                        rows=[r for r in rows if not bool(r.get("retired"))]
                    # Keep durable history until management explicitly forgets it.
                    # ONLINE/OFFLINE is computed from heartbeat age by each client.
                    rows.sort(key=lambda r: (
                        int(r.get("sort_order") or 0),
                        0 if str(r.get("node_role") or "").lower() == "store hub" else 1,
                        str(r.get("node_name") or "").casefold(),
                        str(r.get("computer_name") or "").casefold(),
                        str(r.get("node_id") or ""),
                    ))
                    _send(self.request, state.fernet, {"ok": True, "server_time": now, "terminals": rows})
                    continue
                if op == "update_terminal_registry":
                    node_id=str(req.get("node_id") or "").strip()
                    if not node_id:raise sqlite3.OperationalError("Terminal update requires node_id")
                    updated=state.update_terminal_registry(node_id,dict(req.get("fields") or {}))
                    _send(self.request,state.fernet,{"ok":True,"updated":bool(updated)})
                    continue
                if op == "queue_terminal_command":
                    node_id = str(req.get("node_id") or "").strip()
                    action = str(req.get("action") or "").strip().upper()
                    if not node_id or not action:
                        raise sqlite3.OperationalError("Terminal command requires node_id and action")
                    now = time.time()
                    cmd = {
                        "command_id": uuid.uuid4().hex,
                        "node_id": node_id,
                        "action": action,
                        "payload": dict(req.get("payload") or {}),
                        "requested_by": str(req.get("requested_by") or ""),
                        "requested_role": str(req.get("requested_role") or ""),
                        "created_epoch": now,
                        "expires_epoch": now + max(30.0, min(float(req.get("ttl") or 600), 86400.0)),
                        "status": "QUEUED",
                    }
                    with state.command_guard:
                        state.commands.setdefault(node_id, []).append(cmd)
                    _send(self.request, state.fernet, {"ok": True, "command": dict(cmd)})
                    continue
                if op == "ack_terminal_command":
                    node_id = str(req.get("node_id") or "").strip()
                    command_id = str(req.get("command_id") or "").strip()
                    now = time.time(); found = None
                    with state.command_guard:
                        pending = []
                        for cmd in state.commands.get(node_id, []):
                            if str(cmd.get("command_id")) == command_id and found is None:
                                found = dict(cmd)
                            else:
                                pending.append(cmd)
                        state.commands[node_id] = pending
                        if found is not None:
                            found["status"] = str(req.get("status") or "COMPLETED").upper()
                            found["result"] = str(req.get("result") or "")
                            found["completed_epoch"] = now
                            state.command_history.append(found)
                            state.command_history = state.command_history[-250:]
                    _send(self.request, state.fernet, {"ok": True, "acknowledged": bool(found)})
                    continue
                if op == "list_terminal_commands":
                    with state.command_guard:
                        pending = [dict(c) for rows in state.commands.values() for c in rows]
                        history = [dict(c) for c in state.command_history]
                    combined = history + pending
                    combined.sort(key=lambda c: float(c.get("created_epoch") or 0), reverse=True)
                    _send(self.request, state.fernet, {"ok": True, "commands": combined[:250]})
                    continue
                if op == "forget_terminal":
                    node_id = str(req.get("node_id") or "").strip()
                    if not node_id:
                        raise sqlite3.OperationalError("Terminal delete requires node_id")
                    active_hub_id=str((state.hub_identity or {}).get("node_id") or "").strip()
                    if active_hub_id and node_id == active_hub_id:
                        _send(self.request,state.fernet,{"ok":True,"protected":True,"deleted":False,"error":"The Store Hub process currently running this network owns this terminal identity and cannot be deleted while it is active."})
                        continue
                    with state.presence_guard:
                        state.presence.pop(node_id, None)
                    with state.command_guard:
                        state.commands.pop(node_id, None)
                    deleted=True
                    try:state.forget_terminal_registry(node_id)
                    except Exception as exc:
                        deleted=False
                        _LOG.warning("Could not remove durable terminal %s: %s",node_id,exc)
                    _send(self.request, state.fernet, {"ok": True,"protected":False,"deleted":bool(deleted)})
                    continue
                cid = str(req.get("cid") or "")
                conn, lock = state.get(cid)
                with lock:
                    if op == "execute":
                        cur = conn.cursor(); params = req.get("params")
                        cur.execute(str(req.get("sql") or ""), params if params is not None else ())
                        rows = cur.fetchall() if cur.description else []
                        desc = [list(x) for x in cur.description] if cur.description else None
                        _send(self.request, state.fernet, {"ok": True, "rows": rows, "description": desc, "rowcount": cur.rowcount, "lastrowid": cur.lastrowid})
                        continue
                    if op == "executemany":
                        cur = conn.cursor(); cur.executemany(str(req.get("sql") or ""), req.get("params") or [])
                        _send(self.request, state.fernet, {"ok": True, "rows": [], "description": None, "rowcount": cur.rowcount, "lastrowid": cur.lastrowid})
                        continue
                    if op == "commit":
                        conn.commit(); _send(self.request, state.fernet, {"ok": True}); continue
                    if op == "rollback":
                        conn.rollback(); _send(self.request, state.fernet, {"ok": True}); continue
                    if op == "close":
                        state.close(cid); owned_cids.discard(cid); _send(self.request, state.fernet, {"ok": True}); return
                    raise sqlite3.OperationalError("Unsupported Store Hub operation")
            except (ConnectionError, BrokenPipeError, ConnectionResetError, EOFError, socket.timeout):
                for cid in list(owned_cids): state.close(cid)
                return
            except InvalidToken:
                try: _send(self.request, state.fernet, {"ok": False, "error": "Authentication failed"})
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
                for cid in list(owned_cids): state.close(cid)
                return
            except Exception as ex:
                try: _send(self.request, state.fernet, {"ok": False, "error": str(ex)})
                except Exception:
                    for cid in list(owned_cids): state.close(cid)
                    return


class StoreHubServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    def __init__(self, address, db_path, key, hub_identity=None):
        self.state = _HubState(db_path, key, hub_identity=hub_identity)
        super().__init__(address, _Handler)


def run_server(db_path, key, host="0.0.0.0", port=DEFAULT_PORT, ready_event=None, hub_identity=None):
    srv = StoreHubServer((host, int(port)), db_path, key, hub_identity=hub_identity)
    if ready_event: ready_event.set()
    try: srv.serve_forever(poll_interval=0.5)
    finally:
        try: srv.server_close()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def start_server_thread(db_path, key, host="0.0.0.0", port=DEFAULT_PORT, hub_identity=None):
    ready = threading.Event()
    t = threading.Thread(target=run_server, args=(db_path,key,host,port,ready,hub_identity), daemon=True, name="DPN-Store-Hub")
    t.start(); ready.wait(3)
    return t


def _open_socket(host, port, timeout=8):
    try:
        s = socket.create_connection((str(host), int(port)), timeout=timeout)
        s.settimeout(timeout)
        try:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        return s
    except OSError as ex:
        raise sqlite3.OperationalError(f"DPN Store Hub unavailable at {host}:{port}: {ex}") from ex


def _rpc(host, port, key, payload, timeout=8):
    # One-shot RPC remains for discovery/health checks. Database traffic uses
    # RemoteConnection._rpc_persistent() below.
    f = Fernet(normalize_key(key))
    try:
        with _open_socket(host, port, timeout) as s:
            _send(s, f, payload); res = _recv(s, f)
    except (OSError, InvalidToken, ConnectionError) as ex:
        raise sqlite3.OperationalError(f"DPN Store Hub unavailable at {host}:{port}: {ex}") from ex
    if not res.get("ok"):
        raise sqlite3.OperationalError(str(res.get("error") or "Store Hub database operation failed"))
    return res


def test_connection(host, port, key, timeout=4):
    return _rpc(host, port, key, {"op":"ping"}, timeout=timeout)


def send_terminal_heartbeat(host, port, key, terminal: dict, timeout=3):
    """Send one small encrypted presence heartbeat directly to the Store Hub."""
    return _rpc(host, port, key, {"op": "heartbeat", "terminal": dict(terminal)}, timeout=timeout)


def get_terminal_presence(host, port, key, timeout=3, include_retired=False):
    """Return the Hub-owned live terminal presence registry."""
    return _rpc(host, port, key, {"op": "list_presence", "include_retired": bool(include_retired)}, timeout=timeout)


def queue_terminal_command(host, port, key, node_id, action, payload=None, requested_by="", requested_role="", ttl=600, timeout=3):
    """Queue an encrypted management command for one Store Network terminal."""
    return _rpc(host, port, key, {
        "op": "queue_terminal_command", "node_id": str(node_id),
        "action": str(action), "payload": dict(payload or {}),
        "requested_by": str(requested_by or ""), "requested_role": str(requested_role or ""),
        "ttl": float(ttl),
    }, timeout=timeout)


def ack_terminal_command(host, port, key, node_id, command_id, status="COMPLETED", result="", timeout=3):
    return _rpc(host, port, key, {
        "op": "ack_terminal_command", "node_id": str(node_id),
        "command_id": str(command_id), "status": str(status), "result": str(result or ""),
    }, timeout=timeout)


def list_terminal_commands(host, port, key, timeout=3):
    return _rpc(host, port, key, {"op": "list_terminal_commands"}, timeout=timeout)


def forget_terminal(host, port, key, node_id, timeout=3):
    return _rpc(host, port, key, {"op": "forget_terminal", "node_id": str(node_id)}, timeout=timeout)


def update_terminal_registry(host, port, key, node_id, fields, timeout=3):
    return _rpc(host, port, key, {"op":"update_terminal_registry","node_id":str(node_id),"fields":dict(fields or {})}, timeout=timeout)


class RemoteConnection:
    def __init__(self, host, port, key):
        self.host=str(host); self.port=int(port); self.key=key; self._isolation_level=""
        self._fernet=Fernet(normalize_key(key)); self._timeout=8; self._lock=threading.RLock(); self._closed=False
        self._sock=_open_socket(self.host,self.port,self._timeout)
        try:
            res=self._rpc_persistent({"op":"connect"})
            self.cid=res["cid"]
        except Exception:
            try:self._sock.close()
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            raise
    def _rpc_persistent(self,payload,timeout=None):
        if self._closed:
            raise sqlite3.ProgrammingError("Cannot operate on a closed Store Hub connection")
        with self._lock:
            old_timeout=None
            try:
                if timeout is not None:
                    old_timeout=self._sock.gettimeout(); self._sock.settimeout(timeout)
                _send(self._sock,self._fernet,payload); res=_recv(self._sock,self._fernet)
            except (OSError, InvalidToken, ConnectionError) as ex:
                # Do not blindly replay SQL writes after a transport failure; the
                # Hub may already have executed them. SQLAlchemy will discard the
                # failed connection and safely create a fresh session next time.
                self._closed=True
                try:self._sock.close()
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
                raise sqlite3.OperationalError(f"DPN Store Hub connection lost: {ex}") from ex
            finally:
                if old_timeout is not None and not self._closed:
                    try:self._sock.settimeout(old_timeout)
                    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            if not res.get("ok"):
                raise sqlite3.OperationalError(str(res.get("error") or "Store Hub database operation failed"))
            return res
    def cursor(self): return RemoteCursor(self)
    def commit(self): self._rpc_persistent({"op":"commit","cid":self.cid})
    def rollback(self): self._rpc_persistent({"op":"rollback","cid":self.cid})
    def close(self):
        if self._closed:return
        try:self._rpc_persistent({"op":"close","cid":self.cid},timeout=2)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        finally:
            self._closed=True
            try:self._sock.close()
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    def create_function(self,*args,**kwargs): return None
    def create_collation(self,*args,**kwargs): return None
    def set_authorizer(self,*args,**kwargs): return None
    @property
    def isolation_level(self): return self._isolation_level
    @isolation_level.setter
    def isolation_level(self,v): self._isolation_level=v


class RemoteCursor:
    arraysize=1
    def __init__(self, connection):
        self.connection=connection; self._rows=[]; self._index=0; self.description=None; self.rowcount=-1; self.lastrowid=None
    def execute(self, operation, parameters=None):
        r=self.connection._rpc_persistent({"op":"execute","cid":self.connection.cid,"sql":operation,"params":parameters})
        self._rows=r.get("rows") or []; self._index=0; self.description=[tuple(x) for x in r["description"]] if r.get("description") else None; self.rowcount=int(r.get("rowcount",-1)); self.lastrowid=r.get("lastrowid"); return self
    def executemany(self, operation, seq_of_parameters):
        r=self.connection._rpc_persistent({"op":"executemany","cid":self.connection.cid,"sql":operation,"params":list(seq_of_parameters)})
        self._rows=[]; self._index=0; self.description=None; self.rowcount=int(r.get("rowcount",-1)); self.lastrowid=r.get("lastrowid"); return self
    def fetchone(self):
        if self._index>=len(self._rows):return None
        r=self._rows[self._index];self._index+=1;return tuple(r)
    def fetchmany(self,size=None):
        size=int(size or self.arraysize); chunk=self._rows[self._index:self._index+size];self._index+=len(chunk);return [tuple(x) for x in chunk]
    def fetchall(self):
        chunk=self._rows[self._index:];self._index=len(self._rows);return [tuple(x) for x in chunk]
    def close(self): self._rows=[]; self._index=0
    def setinputsizes(self,*args,**kwargs): return None
    def setoutputsize(self,*args,**kwargs): return None
