"""DPN Aqua Labs Mobile API and installable PWA host.

Runs only on the Store Hub. Android/PWA devices pair with the same temporary
6-digit Store Mesh pairing window used by Windows workstations. Device secrets
are random bearer tokens; only SHA-256 token hashes are stored in the database.
Employee actions additionally require a short-lived employee session token and
are checked against the existing role-permission matrix.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import mimetypes
import os
import secrets
import socket
import threading
import time
import uuid
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from sqlalchemy import func, or_, text

from .auth import verify_employee_pin
from .retail import calculate_sale_totals, normalize_redemption, points_earned, positive_quantity, redemption_value, retail_settings, tier_for_points
from .config import load as load_config
from .returns_cash_office import (
    _finite_cash_amount, _lock_cash_terminal, _lock_open_cash_session, deposit_custody_balance, drawer_metrics, post_deposit_drop,
    post_safe_cash_adjustment, prepare_bank_deposit, process_exchange,
    process_livestock_guarantee, process_return, record_safe_cash_count,
    return_drawer_to_safe, returnable_lines, safe_cash_balance,
    transfer_safe_to_drawer,
)
from .db import (
    Session, Employee, Product, Customer, CustomerProfile, Sale, SaleItem,
    PaymentRecord, MobileCheckoutSubmission, CashSession, CashSessionTerminal, CashTenderAudit,
    PurchaseOrder, PurchaseItem, PurchaseReceipt, PurchaseReceiptItem,
    Supplier, SupplierProduct, InventoryCount, StockAdjustment, HeldSale,
    HeldSaleItem, Livestock, Tank, Reading, SensorMeasurement, Alert,
    MaintenanceWorkOrder, Audit, RolePermission, StoreNode, MobileDeviceAuth,
    RetailSetting, TimeEntry, BreakEntry, EmployeeShift, EndOfDay, EndOfDayDetail, CustomerAccount, LoyaltyTransaction,
    Return, ReturnItem, ReturnPaymentRecord, LivestockGuaranteeClaim,
    CashSafeDrop, CashDrawerMovement, SafeCashTransaction, SafeCashCount, BankDeposit, ApprovalRequest,
)

_LOG = logging.getLogger(__name__)
DEFAULT_PORT = 47823
PAIR_FILE = Path.home() / ".dpn_aqua_labs" / "mobile_pairing.json"
WEB_ROOT = Path(__file__).resolve().parents[1] / "mobile_web"
_SESSIONS: dict[str, dict] = {}
_SESSION_LOCK = threading.RLock()
MOBILE_APP_VERSION = "1.8.3"
MANAGER_APPROVAL_ROLES = {"Admin","Administrator","Owner","Owner / Executive","General Manager","Store Manager","Operations Manager","Manager","Sales Lead"}

def _mobile_discount(value):
    try:discount=float(value or 0)
    except (TypeError,ValueError,OverflowError):raise ValueError('Discount must be a finite number') from None
    if not math.isfinite(discount):raise ValueError('Discount must be a finite number')
    return max(0.0,min(100.0,discount))

def _mobile_register_cart(session, lines):
    cart={}
    for row in lines:
        product=session.get(Product,int(row.get("product_id") or 0));quantity=positive_quantity(row.get("quantity",1))
        if not product or not product.active:raise ValueError("Cart contains an unavailable product")
        quantity+=cart.get(product.id,{}).get("qty",0)
        if product.quantity<quantity:raise ValueError(f"Not enough stock for {product.name}")
        cart[product.id]={"p":product,"qty":quantity}
    return cart

def _mobile_cash_settings():
    cfg=load_config()
    cash=cfg.get("retail_hardware",{}).get("cash_management",{})
    returns=cfg.get("returns",{})
    return {
        "minimum_float":float(cash.get("minimum_float") if cash.get("minimum_float") is not None else 100),
        "deposit_drop_threshold":float(cash.get("safe_drop_threshold") if cash.get("safe_drop_threshold") is not None else 500),
        "return_manager_threshold":float(returns.get("manager_approval_threshold") if returns.get("manager_approval_threshold") is not None else 100),
    }

def _is_manager_role(role:str)->bool:
    return str(role or "") in MANAGER_APPROVAL_ROLES

class ManagerApprovalRequired(Exception):
    def __init__(self, request_id:int, request_type:str, title:str, amount:float):
        self.request_id=int(request_id); self.request_type=request_type; self.title=title; self.amount=float(amount or 0)
        super().__init__("Manager approval request was sent.")

def _sanitized_approval_details(body:dict)->str:
    safe={}
    blocked={"manager_pin","pin","card_number","cvv","track_data","device_token","employee_session"}
    for k,v in (body or {}).items():
        if str(k).lower() in blocked or str(k).startswith("_") or k=="approval_request_id":
            continue
        if isinstance(v,(str,int,float,bool,type(None),list,dict)):
            safe[k]=v
    try:return json.dumps(safe,default=str,separators=(",",":"))[:12000]
    except Exception:return "{}"

def _approval_row_dict(session,row:ApprovalRequest):
    req=session.get(Employee,row.requested_by_id); dec=session.get(Employee,row.decided_by_id) if row.decided_by_id else None
    return {"id":row.id,"request_type":row.request_type,"title":row.title,"requested_by_id":row.requested_by_id,
            "requested_by":req.name if req else f"Employee {row.requested_by_id}","terminal":row.terminal_node_id,
            "amount":float(row.amount or 0),"status":row.status,"requested_at":_iso(row.requested_at),
            "expires_at":_iso(row.expires_at),"decided_by":dec.name if dec else "","decided_at":_iso(row.decided_at),
            "decision_note":row.decision_note or "","consumed_at":_iso(row.consumed_at)}

def _manager_approval(session, emp:dict, body:dict, amount:float=0.0, force:bool=False, request_type:str="MANAGER_ACTION", title:str="Manager approval"):
    threshold=_mobile_cash_settings()["return_manager_threshold"]
    if _is_manager_role(emp.get("role")):
        return int(emp["id"])
    if not force and float(amount or 0)<=threshold+0.001:
        return None
    # Approved inbox requests replace shared manager PIN entry. Legacy manager
    # credentials remain accepted for backwards compatibility with old clients.
    approval_id=int(body.get("approval_request_id") or 0)
    if approval_id:
        row=session.get(ApprovalRequest,approval_id)
        if not row or row.requested_by_id!=int(emp["id"]) or row.request_type!=request_type:
            raise PermissionError("This manager approval does not match the requested action.")
        if row.status!="APPROVED" or row.consumed_at is not None:
            raise PermissionError(f"Manager approval #{approval_id} is not available ({row.status}).")
        if row.expires_at and row.expires_at<datetime.now():
            row.status="EXPIRED";session.commit();raise PermissionError("Manager approval expired. Request a new approval.")
        if abs(float(row.amount or 0)-float(amount or 0))>0.02:
            raise PermissionError("The approved amount does not match this transaction.")
        row.status="CONSUMED";row.consumed_at=datetime.now();session.commit()
        return int(row.decided_by_id or 0) or None
    username=str(body.get("manager_username") or "").strip();pin=str(body.get("manager_pin") or "").strip()
    if username and pin:
        mgr=session.query(Employee).filter(func.lower(Employee.username)==username.lower(),Employee.active==True).first()
        if not mgr or not verify_employee_pin(mgr,pin) or not _is_manager_role(mgr.role):
            raise PermissionError("Manager approval was rejected. A Sales Lead or higher is required.")
        return mgr.id
    node_id=str(body.get("_node_id") or "")[:80]
    recent_cutoff=datetime.now()-timedelta(minutes=3);details=_sanitized_approval_details(body);rounded_amount=round(float(amount or 0),2)
    row=(session.query(ApprovalRequest).filter(ApprovalRequest.requested_by_id==int(emp["id"]),ApprovalRequest.request_type==request_type,
        ApprovalRequest.terminal_node_id==node_id,ApprovalRequest.status=="PENDING",ApprovalRequest.requested_at>=recent_cutoff,
        ApprovalRequest.amount>=rounded_amount-.01,ApprovalRequest.amount<=rounded_amount+.01,ApprovalRequest.details_json==details).order_by(ApprovalRequest.id.desc()).first())
    if row is None:
        row=ApprovalRequest(request_type=request_type,title=title,requested_by_id=int(emp["id"]),terminal_node_id=node_id,amount=rounded_amount,
            details_json=details,status="PENDING",requested_at=datetime.now(),expires_at=datetime.now()+timedelta(minutes=30))
        session.add(row);session.flush();_audit(session,emp["id"],"MOBILE_APPROVAL_REQUEST",f"Approval #{row.id} {request_type} ${float(amount or 0):.2f}");session.commit()
    raise ManagerApprovalRequired(row.id,request_type,title,amount)

def _open_mobile_drawer(session, node_id:str):
    return (session.query(CashSession)
            .join(CashSessionTerminal,CashSessionTerminal.cash_session_id==CashSession.id)
            .filter(CashSessionTerminal.node_id==node_id,CashSession.status=="OPEN")
            .order_by(CashSession.id.desc()).first())

def _return_estimate(session,sale_id:int,selections:list[dict])->float:
    lines={x["sale_item_id"]:x for x in returnable_lines(session,int(sale_id))}
    total=0.0
    for row in selections or []:
        sid=int(row.get("sale_item_id") or 0); qty=max(0,int(row.get("quantity") or 0)); line=lines.get(sid)
        if line and qty: total+=float(line["unit_refund"])*qty
    return round(total,2)

def mobile_device_control(node_id: str, action: str, requested_by: str = "Management", message: str = "") -> dict:
    """Apply an authoritative mobile control directly in the shared Store Hub database."""
    node_id=str(node_id or "").strip(); action=str(action or "").upper().strip()
    if not node_id.startswith("MOB-"):
        raise ValueError("The selected terminal is not a DPN Aqua Labs mobile device.")
    now=time.time()
    with Session() as s:
        auth=s.query(MobileDeviceAuth).filter_by(node_id=node_id).first()
        node=s.query(StoreNode).filter_by(node_id=node_id).first()
        if not auth: raise ValueError("Mobile device authorization record was not found.")
        if action=="FORCE_SIGN_OUT":
            auth.force_logout_epoch=now;auth.session_expires_at=None
            if node:node.state="SIGNED OUT";node.last_user="";node.signed_in_since_epoch=0
        elif action=="LOCK":
            auth.locked=True;auth.lock_message=(message or "This mobile terminal is locked by management.")[:500];auth.force_logout_epoch=now;auth.session_expires_at=None
            if node:node.locked=True;node.locked_by=requested_by;node.locked_since_epoch=now;node.state="LOCKED";node.last_user="";node.signed_in_since_epoch=0
        elif action=="UNLOCK":
            auth.locked=False;auth.lock_message=""
            if node:node.locked=False;node.locked_by="";node.locked_since_epoch=0;node.state="SIGNED OUT"
        elif action=="DISABLE_LOGIN":
            auth.login_enabled=False;auth.force_logout_epoch=now;auth.session_expires_at=None
            if node:node.state="SIGNED OUT";node.last_user="";node.signed_in_since_epoch=0
        elif action=="ENABLE_LOGIN":
            auth.login_enabled=True
        elif action=="REVOKE_PAIRING":
            auth.enabled=False;auth.login_enabled=False;auth.force_logout_epoch=now;auth.session_expires_at=None
            if node:node.disabled=True;node.state="DISABLED";node.last_user="";node.signed_in_since_epoch=0
        elif action=="RESTORE_PAIRING":
            auth.enabled=True;auth.login_enabled=True
            if node:node.disabled=False;node.active=True;node.retired=False;node.state="SIGNED OUT"
        elif action in {"RELOAD_APP","CLEAR_APP_CACHE"}:
            auth.pending_command=action;auth.pending_command_epoch=now
        else: raise ValueError(f"Unsupported mobile control: {action}")
        _audit(s,None,"MOBILE_ADMIN_CONTROL",f"{action} {node_id} by {requested_by}"+(f" • {message[:200]}" if message else ""));s.commit()
    if action in {"FORCE_SIGN_OUT","LOCK","DISABLE_LOGIN","REVOKE_PAIRING"}:
        with _SESSION_LOCK:
            for tok,item in list(_SESSIONS.items()):
                if item.get("node_id")==node_id:_SESSIONS.pop(tok,None)
    return {"ok":True,"node_id":node_id,"action":action}


def mobile_device_status(node_id: str) -> dict:
    with Session() as s:
        auth=s.query(MobileDeviceAuth).filter_by(node_id=str(node_id or "")).first()
        if not auth:return {}
        return {"node_id":auth.node_id,"enabled":bool(auth.enabled),"login_enabled":bool(auth.login_enabled),"locked":bool(auth.locked),
                "lock_message":auth.lock_message or "","last_employee_name":auth.last_employee_name or "",
                "last_login_at":_iso(auth.last_login_at),"session_expires_at":_iso(auth.session_expires_at),"app_version":auth.app_version or "",
                "pending_command":auth.pending_command or "","pending_command_epoch":float(auth.pending_command_epoch or 0)}


ROLE_FALLBACK = {
    "Admin": {"*"}, "Administrator": {"*"}, "Owner": {"*"}, "Owner / Executive": {"*"}, "General Manager": {"*"},
    "Store Manager": {"pos","customers","orders","loyalty","returns","inventory_view","inventory","livestock","cash","timeclock","endofday","reports","tank_view","alerts","maintenance","users","audit"},
    "Operations Manager": {"pos","customers","orders","returns","inventory_view","inventory","livestock","purchasing","suppliers","cash","timeclock","endofday","reports","tank_view","tanks","equipment_view","alerts","maintenance","audit"},
    "Inventory Manager": {"pos","customers","inventory_view","inventory","livestock","purchasing","suppliers","reports","tank_view","audit"},
    "Aquatics Manager": {"customers","orders","inventory_view","livestock","reports","tank_view","tanks","devices","equipment_view","equipment_control","thresholds","alerts","automation","notifications","maintenance","history","audit"},
    "Aquarium Technician": {"inventory_view","livestock","tank_view","tanks","devices","equipment_view","equipment_control","thresholds","alerts","automation","maintenance","history"},
    "Sales Lead": {"pos","customers","orders","loyalty","returns","inventory_view","livestock","cash","timeclock","reports","tank_view","alerts"},
    "Cashier": {"pos","customers","orders","loyalty","returns","inventory_view","livestock","cash","timeclock","tank_view"},
    "Customer Service": {"customers","orders","loyalty","returns","inventory_view","livestock","reports","tank_view"},
    "Auditor": {"inventory_view","reports","tank_view","history","endofday","audit"},
    "Manager": {"pos","customers","orders","loyalty","returns","inventory_view","inventory","livestock","purchasing","suppliers","cash","timeclock","endofday","reports","tank_view","tanks","equipment_view","equipment_control","thresholds","alerts","automation","notifications","maintenance","history","audit"},
}


def _iso(value):
    return value.isoformat(timespec="seconds") if isinstance(value, datetime) else None


def _hash_token(token: str) -> str:
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def _permissions(role: str) -> set[str]:
    with Session() as s:
        rows=s.query(RolePermission).filter_by(role=role).all()
        if rows:
            return {r.permission for r in rows if r.enabled}
    return set(ROLE_FALLBACK.get(role,set()))


def _allowed(role: str, permission: str) -> bool:
    p=_permissions(role)
    return "*" in p or permission in p


def open_mobile_pairing(pin: str, expires_epoch: float, facility: str = "DPN Aqua Labs", hub_host: str = ""):
    PAIR_FILE.parent.mkdir(parents=True,exist_ok=True)
    data={"pin_hash":_hash_token(pin),"expires_epoch":float(expires_epoch),"facility":facility,"hub_host":hub_host,"port":DEFAULT_PORT}
    PAIR_FILE.write_text(json.dumps(data,indent=2),encoding="utf-8")


def close_mobile_pairing():
    try: PAIR_FILE.unlink(missing_ok=True)
    except Exception as exc: _LOG.debug("Could not close mobile pairing file",exc_info=exc)


def _pairing_valid(pin: str) -> tuple[bool,dict]:
    try:
        data=json.loads(PAIR_FILE.read_text(encoding="utf-8"))
        ok=float(data.get("expires_epoch") or 0)>time.time() and secrets.compare_digest(str(data.get("pin_hash") or ""),_hash_token(pin))
        return bool(ok),data
    except Exception:
        return False,{}


def _device_from_header(headers):
    auth=str(headers.get("Authorization") or "")
    if not auth.startswith("Bearer "): return None
    token=auth[7:].strip()
    if not token:return None
    digest=_hash_token(token)
    with Session() as s:
        row=s.query(MobileDeviceAuth).filter_by(token_hash=digest,enabled=True).first()
        if not row:return None
        row.last_seen=datetime.now()
        node=s.query(StoreNode).filter_by(node_id=row.node_id).first()
        # Desktop Terminal Command Center remains authoritative. A disabled,
        # retired, deleted, or inactive mobile terminal cannot authenticate.
        if not node or bool(node.disabled) or bool(node.retired) or not bool(node.active):
            return None
        node.last_seen=datetime.now();node.state=node.state or "ACTIVE"
        s.commit()
        return {"id":row.id,"node_id":row.node_id,"name":row.device_name,"platform":row.platform,"app_version":row.app_version,
                "login_enabled":bool(row.login_enabled),"locked":bool(row.locked),"lock_message":row.lock_message or "",
                "force_logout_epoch":float(row.force_logout_epoch or 0),"last_employee_name":row.last_employee_name or "",
                "last_login_at":_iso(row.last_login_at),"session_expires_at":_iso(row.session_expires_at),
                "pending_command":row.pending_command or "","pending_command_epoch":float(row.pending_command_epoch or 0)}


def _employee_session(headers, device, permission: str|None=None):
    token=str(headers.get("X-Employee-Session") or "").strip()
    if not token:return None
    with _SESSION_LOCK:
        item=_SESSIONS.get(token)
        if not item:return None
        if item.get("expires",0)<time.time() or item.get("node_id")!=device.get("node_id"):
            _SESSIONS.pop(token,None);return None
        if bool(device.get("locked")) or not bool(device.get("login_enabled",True)) or float(item.get("created",0))<=float(device.get("force_logout_epoch") or 0):
            _SESSIONS.pop(token,None);return None
    with Session() as s:
        e=s.get(Employee,int(item["employee_id"]))
        if not e or not e.active:return None
        if permission and not _allowed(e.role,permission):return None
        return {"id":e.id,"username":e.username,"name":e.name,"role":e.role,"permissions":sorted(_permissions(e.role))}


def _json_body(handler):
    try:
        n=int(handler.headers.get("Content-Length") or 0)
        if n<=0:return {}
        return json.loads(handler.rfile.read(min(n,2_000_000)).decode("utf-8"))
    except Exception:
        return {}


def _reserved_quantity(session, product_id: int) -> int:
    return int(session.query(func.coalesce(func.sum(HeldSaleItem.quantity),0)).filter(HeldSaleItem.product_id==product_id).scalar() or 0)


def _on_order(session, product_id: int) -> int:
    value=session.query(func.coalesce(func.sum(PurchaseItem.quantity-PurchaseItem.received_quantity),0)).join(PurchaseOrder,PurchaseOrder.id==PurchaseItem.po_id).filter(
        PurchaseItem.product_id==product_id, PurchaseOrder.status.in_(["APPROVED","ORDERED","PARTIAL"])
    ).scalar()
    return max(0,int(value or 0))


def _product_dict(session,p):
    reserved=_reserved_quantity(session,p.id); on_order=_on_order(session,p.id)
    return {"id":p.id,"sku":p.sku,"barcode":p.barcode,"name":p.name,"category":p.category,"cost":p.cost,"price":p.price,
            "on_hand":p.quantity,"reserved":reserved,"available":max(0,int(p.quantity)-reserved),"on_order":on_order,
            "reorder_point":p.reorder_point,"safety_stock":p.safety_stock,"max_stock":p.max_stock,"location":p.stock_location,
            "bin":p.bin_location,"vendor_sku":p.vendor_sku,"active":bool(p.active)}


def _audit(session, employee_id, action, details):
    session.add(Audit(employee_id=employee_id,action=action,details=details))

def _dashboard_profile(emp:dict)->dict:
    role=str(emp.get("role") or "")
    p=set(emp.get("permissions") or [])
    if _is_manager_role(role) or "*" in p or "endofday" in p:
        return {"key":"manager","label":"Management Command Center","accent":"MANAGER"}
    if "purchasing" in p or "inventory" in p:
        return {"key":"inventory","label":"Inventory Operations","accent":"INVENTORY"}
    if "tanks" in p or "maintenance" in p or role in {"Aquatics Manager","Aquarium Technician"}:
        return {"key":"aquatics","label":"Aquatics Operations","accent":"AQUATICS"}
    if "pos" in p:
        return {"key":"cashier","label":"Register Operations","accent":"REGISTER"}
    return {"key":"staff","label":"Store Operations","accent":"STAFF"}

def _today_start():
    n=datetime.now();return n.replace(hour=0,minute=0,second=0,microsecond=0)


class MobileHandler(BaseHTTPRequestHandler):
    server_version="DPN-Aqua-Labs-Mobile/1.2"
    def log_message(self,fmt,*args):
        _LOG.debug("Mobile API: "+fmt,*args)

    def _send(self,status=200,payload=None,ctype="application/json; charset=utf-8",extra=None):
        if isinstance(payload,(dict,list)):
            data=json.dumps(payload,default=str,separators=(",",":")).encode("utf-8")
        elif isinstance(payload,bytes):data=payload
        else:data=str(payload or "").encode("utf-8")
        self.send_response(status);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store" if ctype.startswith("application/json") else "no-cache")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Permissions-Policy","camera=(self)")
        if extra:
            for k,v in extra.items():self.send_header(k,v)
        self.end_headers();self.wfile.write(data)

    def _error(self,status,msg):self._send(status,{"ok":False,"error":msg})

    def _route(self):
        u=urlparse(self.path);return u.path,parse_qs(u.query)

    def do_GET(self):
        path,q=self._route()
        if path in {"/","/mobile","/mobile/"}:return self._static("index.html")
        if path.startswith("/mobile/"):return self._static(path[len("/mobile/"):])
        if path=="/api/v1/health":
            return self._send(200,{"ok":True,"service":"DPN Aqua Labs Mobile API","version":MOBILE_APP_VERSION,"time":_iso(datetime.now())})
        device=_device_from_header(self.headers)
        if not device:return self._error(401,"This mobile device is not paired or has been disabled.")
        if path=="/api/v1/device":
            return self._send(200,{"ok":True,"device":device})
        emp=_employee_session(self.headers,device)
        if not emp:return self._error(401,"Employee login required.")
        try:return self._get_api(path,q,device,emp)
        except PermissionError as exc:return self._error(403,str(exc))
        except Exception as exc:
            _LOG.error("Mobile GET failed (%s)",type(exc).__name__);return self._error(500,"Unable to load data. Verify the store connection and try again.")

    def do_POST(self):
        path,q=self._route();body=_json_body(self)
        if path=="/api/v1/pair":return self._pair(body)
        device=_device_from_header(self.headers)
        if not device:return self._error(401,"This mobile device is not paired or has been disabled.")
        if path=="/api/v1/login":return self._login(device,body)
        if path=="/api/v1/logout":return self._logout(device)
        if path=="/api/v1/heartbeat":return self._heartbeat(device,body)
        emp=_employee_session(self.headers,device)
        if not emp:return self._error(401,"Employee login required.")
        try:return self._post_api(path,body,device,emp)
        except ManagerApprovalRequired as exc:
            return self._send(409,{"ok":False,"error":"Manager approval required","approval_required":True,"approval_request_id":exc.request_id,"approval_type":exc.request_type,"title":exc.title,"amount":exc.amount})
        except PermissionError as exc:return self._error(403,str(exc))
        except ValueError as exc:return self._error(400,str(exc))
        except Exception as exc:
            _LOG.error("Mobile POST failed (%s)",type(exc).__name__);return self._error(500,"The request result could not be confirmed. Verify its status before trying again.")

    def _static(self,rel):
        rel=rel or "index.html"
        if ".." in rel:return self._error(404,"Not found")
        f=(WEB_ROOT/rel).resolve()
        if WEB_ROOT.resolve() not in f.parents and f!=WEB_ROOT.resolve():return self._error(404,"Not found")
        if not f.exists() or not f.is_file():return self._error(404,"Not found")
        ctype=mimetypes.guess_type(str(f))[0] or "application/octet-stream"
        extra={}
        if f.name=="manifest.webmanifest":ctype="application/manifest+json"
        if f.name=="service-worker.js":extra["Service-Worker-Allowed"]="/mobile/"
        return self._send(200,f.read_bytes(),ctype,extra)

    def _pair(self,b):
        pin=str(b.get("pairing_code") or "").strip();ok,info=_pairing_valid(pin)
        if not ok:return self._error(403,"Pairing is closed or the 6-digit code is invalid.")
        raw_id=str(b.get("device_id") or "").strip() or secrets.token_hex(12)
        safe="".join(c for c in raw_id.upper() if c.isalnum() or c in "-_")[:48] or secrets.token_hex(8).upper()
        node_id="MOB-"+safe
        token=secrets.token_urlsafe(32);digest=_hash_token(token)
        name=str(b.get("device_name") or "DPN Aqua Labs Mobile")[:160]
        model=str(b.get("device_model") or "")[:160];version=str(b.get("app_version") or MOBILE_APP_VERSION)[:40]
        ip=self.client_address[0] if self.client_address else ""
        with Session() as s:
            auth=s.query(MobileDeviceAuth).filter_by(node_id=node_id).first()
            if auth:
                auth.token_hash=digest;auth.device_name=name;auth.device_model=model;auth.platform="Android/PWA";auth.app_version=version;auth.enabled=True;auth.login_enabled=True;auth.locked=False;auth.lock_message="";auth.force_logout_epoch=time.time();auth.last_seen=datetime.now()
            else:s.add(MobileDeviceAuth(node_id=node_id,token_hash=digest,device_name=name,device_model=model,platform="Android/PWA",app_version=version,enabled=True,last_seen=datetime.now()))
            node=s.query(StoreNode).filter_by(node_id=node_id).first()
            if not node:
                node=StoreNode(node_id=node_id,node_name=name,node_role="Mobile Scanner",computer_name=model,ip_address=ip,location="Sales Floor",department="Mobile",app_version="Mobile "+version,state="SIGNED OUT",active=True,last_seen=datetime.now());s.add(node)
            else:
                node.node_name=name;node.node_role="Mobile Scanner";node.computer_name=model;node.ip_address=ip;node.app_version="Mobile "+version;node.retired=False;node.disabled=False;node.active=True;node.last_seen=datetime.now()
            _audit(s,None,"MOBILE_DEVICE_PAIR",f"Paired {name} ({node_id})");s.commit()
        return self._send(200,{"ok":True,"device_token":token,"node_id":node_id,"facility":info.get("facility") or "DPN Aqua Labs","mobile_url":f"http://{info.get('hub_host') or self.server.server_address[0]}:{DEFAULT_PORT}/mobile/"})

    def _login(self,device,b):
        username=str(b.get("username") or "").strip();pin=str(b.get("pin") or "").strip()
        with Session() as s:
            auth=s.query(MobileDeviceAuth).filter_by(node_id=device["node_id"]).first()
            if not auth or not auth.enabled:return self._error(403,"This mobile terminal has been disabled by management.")
            if not auth.login_enabled:return self._error(403,"Employee sign-in is disabled on this mobile terminal by management.")
            if auth.locked:return self._error(423,auth.lock_message or "This mobile terminal is locked by management.")
            e=s.query(Employee).filter(func.lower(Employee.username)==username.lower(),Employee.active==True).first()
            if not e or not verify_employee_pin(e,pin):return self._error(401,"Invalid username or PIN.")
            tok=secrets.token_urlsafe(32);created=time.time();expires=created+12*3600
            with _SESSION_LOCK:_SESSIONS[tok]={"employee_id":e.id,"node_id":device["node_id"],"created":created,"expires":expires}
            auth.last_employee_id=e.id;auth.last_employee_name=e.name;auth.last_login_at=datetime.now();auth.session_expires_at=datetime.fromtimestamp(expires)
            node=s.query(StoreNode).filter_by(node_id=device["node_id"]).first()
            if node:node.last_user=e.name;node.state="SIGNED IN";node.last_seen=datetime.now();node.signed_in_since_epoch=created
            _audit(s,e.id,"MOBILE_LOGIN",f"Signed into {device['node_id']}");s.commit()
            return self._send(200,{"ok":True,"employee_session":tok,"employee":{"id":e.id,"name":e.name,"username":e.username,"role":e.role,"permissions":sorted(_permissions(e.role))}})

    def _logout(self,device):
        token=str(self.headers.get("X-Employee-Session") or "").strip();employee_id=None
        if token:
            with _SESSION_LOCK:
                item=_SESSIONS.pop(token,None);employee_id=int(item.get("employee_id")) if item and item.get("employee_id") else None
        with Session() as s:
            auth=s.query(MobileDeviceAuth).filter_by(node_id=device["node_id"]).first()
            if auth:auth.session_expires_at=None
            node=s.query(StoreNode).filter_by(node_id=device["node_id"]).first()
            if node:node.state="SIGNED OUT";node.last_user="";node.signed_in_since_epoch=0;node.last_seen=datetime.now()
            _audit(s,employee_id,"MOBILE_LOGOUT",f"Signed out of {device['node_id']}");s.commit()
        return self._send(200,{"ok":True})

    def _heartbeat(self,device,b):
        session_ok=bool(_employee_session(self.headers,device)) if str(self.headers.get("X-Employee-Session") or "").strip() else False
        with Session() as s:
            now_dt=datetime.now();reported_version=str(b.get("app_version") or MOBILE_APP_VERSION)[:40]
            auth=s.query(MobileDeviceAuth).filter_by(node_id=device["node_id"]).first()
            if auth:
                auth.last_seen=now_dt
                if reported_version:auth.app_version=reported_version
            n=s.query(StoreNode).filter_by(node_id=device["node_id"]).first()
            if n:
                n.ip_address=self.client_address[0] if self.client_address else n.ip_address;n.last_seen=now_dt;n.active=True
                n.app_version="Mobile "+reported_version if reported_version else n.app_version
                n.latency_ms=float(b.get("latency_ms")) if b.get("latency_ms") is not None else n.latency_ms
                if b.get("battery") is not None:n.notes=f"Battery {b.get('battery')}%"[:500]
                if not session_ok and n.state=="SIGNED IN":n.state="SIGNED OUT";n.last_user="";n.signed_in_since_epoch=0
            s.commit()
        return self._send(200,{"ok":True,"server_time":time.time(),"session_valid":session_ok,
            "force_sign_out":bool(str(self.headers.get("X-Employee-Session") or "").strip()) and not session_ok,
            "device_locked":bool(device.get("locked")),"login_enabled":bool(device.get("login_enabled",True)),
            "management_message":device.get("lock_message") or "",
            "client_command":device.get("pending_command") or "","client_command_epoch":float(device.get("pending_command_epoch") or 0)})

    def _need(self,emp,perm):
        if not _allowed(emp["role"],perm):raise PermissionError(f"Your role ({emp['role']}) does not have {perm} permission.")

    def _get_api(self,path,q,device,emp):
        with Session() as s:
            if path=="/api/v1/dashboard":
                today=_today_start();profile=_dashboard_profile(emp)
                low=s.query(Product).filter(Product.active==True,Product.quantity<=Product.reorder_point).count()
                out_stock=s.query(Product).filter(Product.active==True,Product.quantity<=0).count()
                alerts=s.query(Alert).filter(Alert.acknowledged==False).count() if hasattr(Alert,'acknowledged') else s.query(Alert).count()
                critical=s.query(Alert).filter(Alert.acknowledged==False,func.upper(Alert.severity).in_(["CRITICAL","HIGH"])).count()
                openwo=s.query(MaintenanceWorkOrder).filter(MaintenanceWorkOrder.status.in_(["OPEN","IN PROGRESS","OVERDUE"])).count()
                overdue_wo=s.query(MaintenanceWorkOrder).filter(MaintenanceWorkOrder.status=="OVERDUE").count()
                qt=s.query(Livestock).filter(Livestock.status.in_(["Quarantine","Treatment"])).count()
                treatment=s.query(Livestock).filter(or_(Livestock.status=="Treatment",Livestock.health_status.in_(["TREATMENT","CRITICAL"]))).count()
                open_po=s.query(PurchaseOrder).filter(PurchaseOrder.status.in_(["PENDING APPROVAL","APPROVED","ORDERED","PARTIAL"])).count()
                sales_q=s.query(Sale).filter(Sale.created_at>=today,Sale.status.in_(["COMPLETED","REFUNDED"]))
                transactions=sales_q.count();sales_total=float(s.query(func.coalesce(func.sum(Sale.total),0)).filter(Sale.created_at>=today,Sale.status.in_(["COMPLETED","REFUNDED"])).scalar() or 0)
                refunds=float(s.query(func.coalesce(func.sum(Return.amount),0)).filter(Return.created_at>=today,Return.status=="COMPLETED").scalar() or 0)
                clocked=s.query(TimeEntry).filter(TimeEntry.status=="OPEN").count()
                pending_approvals=s.query(ApprovalRequest).filter(ApprovalRequest.status=="PENDING",ApprovalRequest.expires_at>datetime.now()).count()
                my_pending=s.query(ApprovalRequest).filter(ApprovalRequest.requested_by_id==emp["id"],ApprovalRequest.status.in_(["PENDING","APPROVED"])).count()
                cs=_open_mobile_drawer(s,device["node_id"]); drawer=drawer_metrics(s,cs) if cs else None
                quick=[]
                candidates=[("scanner","Scan Item","inventory_view"),("register","Register","pos"),("approvals","Approvals",""),("inventory","Inventory","inventory_view"),("receiving","Receive PO","purchasing"),("livestock","Live Stock","livestock"),("tanks","Tank Monitor","tank_view"),("workorders","Work Orders","maintenance"),("cashoffice","Cash Office","cash"),("returns","Returns","returns")]
                for key,label,perm in candidates:
                    if not perm or _allowed(emp["role"],perm):quick.append({"page":key,"label":label})
                return self._send(200,{"ok":True,"dashboard":{"profile":profile,"employee":emp,"device":device,
                    "metrics":{"sales_today":round(sales_total,2),"transactions":transactions,"avg_ticket":round(sales_total/transactions,2) if transactions else 0,"refunds":round(refunds,2),
                    "low_stock":low,"out_stock":out_stock,"open_alerts":alerts,"critical_alerts":critical,"open_work_orders":openwo,"overdue_work_orders":overdue_wo,"quarantine":qt,"treatment":treatment,"open_po":open_po,"clocked_in":clocked,"pending_approvals":pending_approvals,"my_approvals":my_pending,
                    "safe_cash":safe_cash_balance(s),"deposit_custody":deposit_custody_balance(s),"drawer_expected":drawer["expected"] if drawer else None},"quick_actions":quick}})
            if path=="/api/v1/products":
                self._need(emp,"inventory_view");term=str((q.get("q") or [""])[0]).strip();qry=s.query(Product)
                if term:qry=qry.filter(or_(Product.name.ilike(f"%{term}%"),Product.sku.ilike(f"%{term}%"),Product.barcode.ilike(f"%{term}%"),Product.category.ilike(f"%{term}%")))
                rows=qry.order_by(Product.name).limit(300).all();return self._send(200,{"ok":True,"products":[_product_dict(s,p) for p in rows]})
            if path.startswith("/api/v1/products/"):
                self._need(emp,"inventory_view");p=s.get(Product,int(path.rsplit('/',1)[1]));
                if not p:return self._error(404,"Product not found")
                return self._send(200,{"ok":True,"product":_product_dict(s,p)})
            if path=="/api/v1/purchase-orders":
                self._need(emp,"purchasing");rows=s.query(PurchaseOrder).order_by(PurchaseOrder.created_at.desc()).limit(200).all()
                return self._send(200,{"ok":True,"purchase_orders":[{"id":x.id,"po_number":x.po_number or f"PO-{x.id}","supplier":x.supplier,"status":x.status,"total":x.total,"expected_at":_iso(x.expected_at),"created_at":_iso(x.created_at)} for x in rows]})
            if path.startswith("/api/v1/purchase-orders/"):
                self._need(emp,"purchasing");pid=int(path.rsplit('/',1)[1]);po=s.get(PurchaseOrder,pid)
                if not po:return self._error(404,"PO not found")
                lines=[]
                for x in s.query(PurchaseItem).filter_by(po_id=pid).all():
                    p=s.get(Product,x.product_id);lines.append({"id":x.id,"product_id":x.product_id,"name":p.name if p else "","sku":p.sku if p else "","ordered":x.quantity,"received":x.received_quantity,"remaining":max(0,x.quantity-x.received_quantity),"unit_cost":x.unit_cost})
                return self._send(200,{"ok":True,"purchase_order":{"id":po.id,"po_number":po.po_number or f"PO-{po.id}","supplier":po.supplier,"status":po.status,"notes":po.notes,"lines":lines}})
            if path=="/api/v1/livestock":
                self._need(emp,"livestock");term=str((q.get("q") or [""])[0]).strip();qry=s.query(Livestock)
                if term:qry=qry.filter(or_(Livestock.tag.ilike(f"%{term}%"),Livestock.name.ilike(f"%{term}%"),Livestock.species.ilike(f"%{term}%"),Livestock.tank.ilike(f"%{term}%")))
                rows=qry.order_by(Livestock.updated_at.desc()).limit(300).all();return self._send(200,{"ok":True,"livestock":[{"id":x.id,"tag":x.tag,"name":x.name,"species":x.species,"quantity":x.quantity,"tank":x.tank,"status":x.status,"health":x.health_status,"acclimation":x.acclimation_status,"price":x.price,"supplier":x.supplier_name,"quarantine_end":_iso(x.quarantine_end),"notes":x.notes} for x in rows]})
            if path=="/api/v1/tanks":
                self._need(emp,"tank_view");out=[]
                for t in s.query(Tank).filter_by(active=True).order_by(Tank.name).all():
                    r=s.query(Reading).filter_by(tank_id=t.id).order_by(Reading.created_at.desc()).first()
                    out.append({"id":t.id,"name":t.name,"location":t.location,"status":t.status,"type":t.tank_type,"gallons":t.capacity_gallons,"reading":({"time":_iso(r.created_at),"temp":r.temperature,"ph":r.ph,"level":r.water_level,"orp":r.orp_mv,"ec":r.ec_us_cm,"tds":r.tds_ppm,"do":r.dissolved_oxygen_mg_l,"do_percent":r.dissolved_oxygen_percent,"flow":r.flow_rate_gph,"leak":r.leak_detected} if r else None)})
                return self._send(200,{"ok":True,"tanks":out})
            if path=="/api/v1/work-orders":
                self._need(emp,"maintenance");status=str((q.get("status") or [""])[0]).upper();qry=s.query(MaintenanceWorkOrder)
                if status:qry=qry.filter(MaintenanceWorkOrder.status==status)
                rows=qry.order_by(MaintenanceWorkOrder.due_at).limit(300).all();return self._send(200,{"ok":True,"work_orders":[{"id":x.id,"title":x.title,"tank":x.tank_name,"asset":x.asset_name,"priority":x.priority,"status":x.status,"due_at":_iso(x.due_at),"procedure":x.procedure,"notes":x.notes} for x in rows]})
            if path=="/api/v1/customers":
                self._need(emp,"customers");term=str((q.get("q") or [""])[0]).strip();customer_id=int(str((q.get("id") or ["0"])[0]) or 0);qry=s.query(Customer)
                if customer_id:qry=qry.filter(Customer.id==customer_id)
                elif term:qry=qry.filter(or_(Customer.name.ilike(f"%{term}%"),Customer.phone.ilike(f"%{term}%"),Customer.email.ilike(f"%{term}%")))
                rows=qry.order_by(Customer.name).limit(250).all();out=[];settings=retail_settings(s)
                for x in rows:
                    if x.name=="Walk-In Customer":continue
                    a=s.query(CustomerAccount).filter_by(customer_id=x.id).first();pts=int(a.loyalty_points if a else 0)
                    out.append({"id":x.id,"name":x.name,"phone":x.phone,"email":x.email,"notes":x.notes,"loyalty_points":pts,"loyalty_value":redemption_value(pts,settings),"store_credit":float(a.store_credit if a else 0),"tier":str(a.tier if a else "Member")})
                loyalty={"enabled":bool(settings.loyalty_enabled),"redemption_enabled":bool(getattr(settings,"redemption_enabled",True)),"points_per_dollar":float(settings.points_per_dollar or 0),"redemption_points_per_dollar":int(getattr(settings,"redemption_points_per_dollar",100) or 100),"minimum_redemption_points":int(getattr(settings,"minimum_redemption_points",100) or 0),"max_redemption_percent":float(getattr(settings,"max_redemption_percent",100) or 0)}
                return self._send(200,{"ok":True,"customers":out,"loyalty":loyalty})
            if path=="/api/v1/suppliers":
                self._need(emp,"suppliers");rows=s.query(Supplier).order_by(Supplier.name).all();return self._send(200,{"ok":True,"suppliers":[{"id":x.id,"name":x.name,"code":x.supplier_code,"category":x.category,"contact":x.contact_name,"phone":x.phone,"email":x.email,"lead_days":x.lead_time_days,"rating":x.rating,"preferred":x.preferred,"active":x.active} for x in rows]})
            if path=="/api/v1/reorder":
                self._need(emp,"purchasing");out=[]
                for p in s.query(Product).filter_by(active=True).order_by(Product.name).all():
                    onorder=_on_order(s,p.id);target=max(p.max_stock,p.reorder_point,p.safety_stock);available=max(0,p.quantity-_reserved_quantity(s,p.id));suggest=max(0,target-(available+onorder))
                    if suggest>0:out.append({**_product_dict(s,p),"suggested_order":suggest})
                return self._send(200,{"ok":True,"reorder":out})
            if path=="/api/v1/returns/sales":
                self._need(emp,"returns");term=str((q.get("q") or [""])[0]).strip();qry=s.query(Sale).filter(Sale.status.in_(["COMPLETED","REFUNDED"]))
                if term:
                    if term.isdigit(): qry=qry.filter(Sale.id==int(term))
                    else:
                        cust_ids=[x.id for x in s.query(Customer).filter(or_(Customer.name.ilike(f"%{term}%"),Customer.phone.ilike(f"%{term}%"),Customer.email.ilike(f"%{term}%"))).limit(100).all()]
                        if cust_ids: qry=qry.filter(Sale.customer_id.in_(cust_ids))
                        else: qry=qry.filter(Sale.payment_method.ilike(f"%{term}%"))
                rows=qry.order_by(Sale.created_at.desc()).limit(120).all();out=[]
                for x in rows:
                    c=s.get(Customer,x.customer_id) if x.customer_id else None
                    out.append({"id":x.id,"date":_iso(x.created_at),"customer":c.name if c else "Walk-In Customer","total":float(x.total or 0),"payment":x.payment_method,"return_status":str(getattr(x,"return_status","") or "NONE"),"returnable":bool(returnable_lines(s,x.id))})
                return self._send(200,{"ok":True,"sales":out})
            if path.startswith("/api/v1/returns/sale/"):
                self._need(emp,"returns");sid=int(path.rsplit('/',1)[1]);sale=s.get(Sale,sid)
                if not sale:return self._error(404,"Sale not found")
                c=s.get(Customer,sale.customer_id) if sale.customer_id else None;lines=[]
                for x in returnable_lines(s,sid):
                    p=x["product"];lines.append({"sale_item_id":x["sale_item_id"],"product_id":x["product_id"],"name":p.name if p else "Product","sku":p.sku if p else "","sold":x["sold_qty"],"remaining":x["remaining_qty"],"unit_refund":round(float(x["unit_refund"]),2),"unit_price":float(x["unit_price"])})
                return self._send(200,{"ok":True,"sale":{"id":sale.id,"date":_iso(sale.created_at),"customer_id":sale.customer_id,"customer":c.name if c else "Walk-In Customer","total":float(sale.total or 0),"payment":sale.payment_method,"return_status":str(getattr(sale,"return_status","") or "NONE"),"lines":lines}})
            if path=="/api/v1/returns/history":
                self._need(emp,"returns");rows=s.query(Return).order_by(Return.created_at.desc()).limit(200).all();out=[]
                for x in rows:
                    c=s.get(Customer,x.customer_id) if x.customer_id else None;e=s.get(Employee,x.employee_id) if x.employee_id else None
                    out.append({"id":x.id,"number":x.return_number or f"RET-{x.id}","sale_id":x.sale_id,"type":x.return_type,"amount":float(x.amount or 0),"refund_method":x.refund_method,"reason":x.reason,"customer":c.name if c else "Walk-In Customer","employee":e.name if e else "System","exchange_sale_id":x.exchange_sale_id,"created_at":_iso(x.created_at)})
                claims=[]
                for x in s.query(LivestockGuaranteeClaim).order_by(LivestockGuaranteeClaim.created_at.desc()).limit(100).all():
                    claims.append({"id":x.id,"number":x.claim_number,"sale_id":x.sale_id,"livestock_id":x.livestock_id,"amount":float(x.amount or 0),"resolution":x.resolution,"reason":x.reason,"status":x.status,"created_at":_iso(x.created_at)})
                return self._send(200,{"ok":True,"returns":out,"guarantees":claims})
            if path=="/api/v1/cash-office":
                self._need(emp,"cash");settings=_mobile_cash_settings();cs=_open_mobile_drawer(s,device["node_id"]);metrics=drawer_metrics(s,cs) if cs else None
                txs=s.query(SafeCashTransaction).order_by(SafeCashTransaction.created_at.desc()).limit(100).all();drops=s.query(CashSafeDrop).order_by(CashSafeDrop.created_at.desc()).limit(100).all();deps=s.query(BankDeposit).order_by(BankDeposit.created_at.desc()).limit(50).all();last_count=s.query(SafeCashCount).order_by(SafeCashCount.created_at.desc()).first()
                return self._send(200,{"ok":True,"cash_office":{"safe_cash":safe_cash_balance(s),"deposit_custody":deposit_custody_balance(s),"settings":settings,"drawer":({"id":cs.id,"opening":float(cs.opening or 0),"opened_at":_iso(cs.opened_at),"expected":metrics["expected"],"net_cash":metrics["net_cash"],"movement_total":metrics["movement_total"],"cash_refund_total":metrics["cash_refund_total"],"safe_cash_loan_total":metrics["safe_cash_loan_total"],"safe_cash_return_total":metrics["safe_cash_return_total"],"drop_total":metrics["drop_total"],"tender_variance":metrics["tender_variance"]} if cs else None),"safe_transactions":[{"id":x.id,"type":x.transaction_type,"amount":float(x.amount or 0),"reference":x.reference,"witness":x.witness,"status":x.status,"created_at":_iso(x.created_at)} for x in txs],"deposit_drops":[{"id":x.id,"drawer_id":x.cash_session_id,"amount":float(x.amount or 0),"bag_id":x.bag_id,"reason":x.reason,"status":x.status,"bank_deposit_id":x.bank_deposit_id,"created_at":_iso(x.created_at)} for x in drops],"bank_deposits":[{"id":x.id,"number":x.deposit_number,"amount":float(x.amount or 0),"bag_id":x.bag_id,"bank_reference":x.bank_reference,"status":x.status,"created_at":_iso(x.created_at)} for x in deps],"last_count":({"id":last_count.id,"expected":last_count.expected,"counted":last_count.counted,"variance":last_count.variance,"created_at":_iso(last_count.created_at)} if last_count else None)}})
            if path=="/api/v1/timeclock":
                self._need(emp,"timeclock");entry=s.query(TimeEntry).filter_by(employee_id=emp["id"],status="OPEN").order_by(TimeEntry.id.desc()).first();br=None
                if entry:br=s.query(BreakEntry).filter_by(time_entry_id=entry.id,ended_at=None).order_by(BreakEntry.id.desc()).first()
                shifts=s.query(EmployeeShift).filter(EmployeeShift.employee_id==emp["id"],EmployeeShift.ends_at>=datetime.now()-timedelta(days=1)).order_by(EmployeeShift.starts_at).limit(20).all()
                return self._send(200,{"ok":True,"timeclock":{"clocked_in":bool(entry),"entry_id":entry.id if entry else None,"clock_in":_iso(entry.clock_in) if entry else None,"break":({"id":br.id,"type":br.break_type,"started_at":_iso(br.started_at)} if br else None),"shifts":[{"id":x.id,"starts_at":_iso(x.starts_at),"ends_at":_iso(x.ends_at),"role":x.role_label,"location":x.location,"status":x.status} for x in shifts]}})
            if path=="/api/v1/approvals":
                now=datetime.now();s.query(ApprovalRequest).filter(ApprovalRequest.status.in_(["PENDING","APPROVED"]),ApprovalRequest.expires_at<now).update({ApprovalRequest.status:"EXPIRED"},synchronize_session=False);s.commit()
                if _is_manager_role(emp["role"]):
                    rows=s.query(ApprovalRequest).filter(ApprovalRequest.status.in_(["PENDING","APPROVED","DENIED"])).order_by(ApprovalRequest.id.desc()).limit(150).all()
                    mode="manager"
                else:
                    rows=s.query(ApprovalRequest).filter(ApprovalRequest.requested_by_id==emp["id"]).order_by(ApprovalRequest.id.desc()).limit(100).all();mode="employee"
                return self._send(200,{"ok":True,"mode":mode,"approvals":[_approval_row_dict(s,x) for x in rows],"pending_count":sum(1 for x in rows if x.status=="PENDING")})
            if path=="/api/v1/notification-feed":
                since=float((q.get("since") or ["0"])[0] or 0);cut=datetime.fromtimestamp(since) if since>0 else datetime.now()-timedelta(minutes=2);items=[]
                if _allowed(emp["role"],"alerts"):
                    for a in s.query(Alert).filter(Alert.created_at>=cut,Alert.acknowledged==False).order_by(Alert.created_at).limit(50).all():
                        items.append({"key":f"alert-{a.id}","kind":"ALERT","severity":a.severity,"title":f"{a.severity} Store Alert","message":a.message,"created_at":_iso(a.created_at),"page":"alerts"})
                aq=s.query(ApprovalRequest)
                if _is_manager_role(emp["role"]):aq=aq.filter(ApprovalRequest.status=="PENDING",ApprovalRequest.requested_at>=cut)
                else:aq=aq.filter(ApprovalRequest.requested_by_id==emp["id"],ApprovalRequest.decided_at!=None,ApprovalRequest.decided_at>=cut)
                for r in aq.order_by(ApprovalRequest.id).limit(50).all():
                    if _is_manager_role(emp["role"]):title="Approval Needed";msg=f"{r.title} • {r.amount:.2f}" if r.amount else r.title;created=r.requested_at;severity="WARNING"
                    else:title=f"Approval {r.status.title()}";msg=r.title;created=r.decided_at or r.requested_at;severity="INFO" if r.status=="APPROVED" else "WARNING"
                    items.append({"key":f"approval-{r.id}-{r.status}","kind":"APPROVAL","severity":severity,"title":title,"message":msg,"created_at":_iso(created),"page":"approvals"})
                items.sort(key=lambda x:x.get("created_at") or "")
                return self._send(200,{"ok":True,"items":items,"server_epoch":time.time()})
            if path=="/api/v1/alerts":
                self._need(emp,"alerts");rows=s.query(Alert).order_by(Alert.created_at.desc()).limit(200).all();return self._send(200,{"ok":True,"alerts":[{"id":x.id,"severity":x.severity,"message":x.message,"acknowledged":x.acknowledged,"created_at":_iso(x.created_at),"tank_id":x.tank_id} for x in rows]})
            if path=="/api/v1/reports/end-of-day":
                self._need(emp,"reports");rows=s.query(EndOfDay).order_by(EndOfDay.closed_at.desc()).limit(90).all();out=[]
                for x in rows:
                    d=s.query(EndOfDayDetail).filter_by(end_of_day_id=x.id).first();out.append({"id":x.id,"business_date":x.business_date,"gross_sales":x.gross_sales,"refunds":x.refunds,"cash_sales":x.cash_sales,"card_sales":x.card_sales,"variance":x.variance,"closed_at":_iso(x.closed_at),"transactions":int(d.transaction_count if d else 0),"units":int(d.units_sold if d else 0),"safe_drop_total":float(d.safe_drop_total if d else 0),"safe_cash_expected":float(d.safe_cash_expected if d else 0),"safe_cash_counted":float(d.safe_cash_counted if d else 0),"safe_cash_variance":float(d.safe_cash_variance if d else 0),"deposit_custody_total":float(d.deposit_custody_total if d else 0),"report_path":str(d.report_path if d else "")})
                return self._send(200,{"ok":True,"end_of_day":out})
            if path=="/api/v1/register/status":
                self._need(emp,"pos");cs=_open_mobile_drawer(s,device["node_id"]);settings=_mobile_cash_settings();m=drawer_metrics(s,cs) if cs else None
                return self._send(200,{"ok":True,"drawer":({"id":cs.id,"opening":cs.opening,"opened_at":_iso(cs.opened_at),"expected":m["expected"],"safe_drop_total":m["drop_total"],"safe_cash_loans":m["safe_cash_loan_total"],"safe_cash_returns":m["safe_cash_return_total"],"cash_refunds":m["cash_refund_total"],"deposit_drop_due":bool(settings["deposit_drop_threshold"] and m["expected"]>settings["deposit_drop_threshold"]),"safe_cash_needed":bool(m["expected"]<settings["minimum_float"])} if cs else None),"safe_cash":safe_cash_balance(s),"deposit_custody":deposit_custody_balance(s),"cash_settings":settings})
        return self._error(404,"Unknown mobile API endpoint")

    def _post_api(self,path,b,device,emp):
        b=dict(b or {});b["_node_id"]=device["node_id"]
        with Session() as s:
            if path.startswith("/api/v1/approvals/") and path.endswith("/decision"):
                if not _is_manager_role(emp["role"]):raise PermissionError("Manager role required to decide approval requests.")
                rid=int(path.split("/")[-2]);row=s.get(ApprovalRequest,rid)
                if not row:raise ValueError("Approval request not found")
                if row.status!="PENDING":raise ValueError(f"Approval request is already {row.status}")
                if row.expires_at and row.expires_at<datetime.now():row.status="EXPIRED";s.commit();raise ValueError("Approval request expired")
                decision=str(b.get("decision") or "").upper()
                if decision not in {"APPROVE","DENY"}:raise ValueError("Decision must be APPROVE or DENY")
                row.status="APPROVED" if decision=="APPROVE" else "DENIED";row.decided_by_id=emp["id"];row.decided_at=datetime.now();row.decision_note=str(b.get("note") or "")[:2000]
                _audit(s,emp["id"],"MOBILE_APPROVAL_DECISION",f"Approval #{row.id} {row.status}");s.commit();return self._send(200,{"ok":True,"approval":_approval_row_dict(s,row)})
            if path=="/api/v1/returns":
                self._need(emp,"returns");sid=int(b.get("sale_id") or 0);sels=b.get("selections") or [];estimate=_return_estimate(s,sid,sels);mgr=_manager_approval(s,emp,b,estimate,False,"RETURN","Return / Refund Approval");method=str(b.get("refund_method") or "Original Tender");cs=_open_mobile_drawer(s,device["node_id"]);csid=cs.id if cs else None
                s.close();rid=process_return(sid,sels,emp["id"],method,str(b.get("reason") or "Mobile return"),cash_session_id=csid,manager_id=mgr,notes=str(b.get("notes") or ""),external_ref=str(b.get("external_ref") or ""),gift_card_code=str(b.get("gift_card_code") or ""))
                return self._send(200,{"ok":True,"return_id":rid,"amount":estimate})
            if path=="/api/v1/exchanges":
                self._need(emp,"returns");sid=int(b.get("sale_id") or 0);sels=b.get("selections") or [];estimate=_return_estimate(s,sid,sels);mgr=_manager_approval(s,emp,b,estimate,False,"EXCHANGE","Exchange Approval");cs=_open_mobile_drawer(s,device["node_id"]);csid=cs.id if cs else None
                s.close();rid,newsid,diff=process_exchange(sid,sels,b.get("replacements") or [],emp["id"],str(b.get("difference_method") or "Card"),str(b.get("reason") or "Mobile exchange"),cash_session_id=csid,manager_id=mgr,external_ref=str(b.get("external_ref") or ""),gift_card_code=str(b.get("gift_card_code") or ""),notes=str(b.get("notes") or ""))
                return self._send(200,{"ok":True,"return_id":rid,"replacement_sale_id":newsid,"difference":diff})
            if path=="/api/v1/livestock-guarantees":
                self._need(emp,"returns");amount=round(float(b.get("amount") or 0),2);mgr=_manager_approval(s,emp,b,amount,False,"LIVESTOCK_GUARANTEE","Livestock Guarantee Approval");cs=_open_mobile_drawer(s,device["node_id"]);csid=cs.id if cs else None
                s.close();claim=process_livestock_guarantee(int(b.get("sale_id") or 0),emp["id"],amount,str(b.get("refund_method") or "Store Credit"),str(b.get("reason") or "Livestock guarantee"),cash_session_id=csid,livestock_id=(int(b.get("livestock_id")) if b.get("livestock_id") else None),manager_id=mgr,water=b.get("water") or {},evidence_path=str(b.get("evidence_path") or ""),notes=str(b.get("notes") or ""),external_ref=str(b.get("external_ref") or ""),gift_card_code=str(b.get("gift_card_code") or ""))
                return self._send(200,{"ok":True,"claim_id":claim})
            if path=="/api/v1/cash-office/deposit-drop":
                self._need(emp,"cash");cs=_open_mobile_drawer(s,device["node_id"]);
                if not cs:raise ValueError("Open this mobile drawer before posting a deposit drop")
                csid=cs.id;s.close();did=post_deposit_drop(emp["id"],csid,float(b.get("amount") or 0),str(b.get("bag_id") or ""),str(b.get("reason") or "Excess drawer cash"),str(b.get("witness") or ""),str(b.get("notes") or ""));return self._send(200,{"ok":True,"drop_id":did})
            if path=="/api/v1/cash-office/safe-to-drawer":
                self._need(emp,"cash");_manager_approval(s,emp,b,float(b.get("amount") or 0),True,"SAFE_TO_DRAWER","Safe Cash → Drawer");cs=_open_mobile_drawer(s,device["node_id"]);
                if not cs:raise ValueError("Open this mobile drawer before receiving Safe Cash")
                csid=cs.id;s.close();tid=transfer_safe_to_drawer(emp["id"],csid,float(b.get("amount") or 0),str(b.get("reference") or "Mobile change-fund loan"),str(b.get("witness") or ""),str(b.get("notes") or ""));return self._send(200,{"ok":True,"transaction_id":tid})
            if path=="/api/v1/cash-office/drawer-to-safe":
                self._need(emp,"cash");_manager_approval(s,emp,b,float(b.get("amount") or 0),True,"DRAWER_TO_SAFE","Drawer → Safe Cash");cs=_open_mobile_drawer(s,device["node_id"]);
                if not cs:raise ValueError("Open this mobile drawer before returning Safe Cash")
                csid=cs.id;s.close();tid=return_drawer_to_safe(emp["id"],csid,float(b.get("amount") or 0),str(b.get("reference") or "Mobile drawer return"),str(b.get("witness") or ""),str(b.get("notes") or ""));return self._send(200,{"ok":True,"transaction_id":tid})
            if path=="/api/v1/cash-office/safe-adjustment":
                self._need(emp,"cash");_manager_approval(s,emp,b,abs(float(b.get("amount") or 0)),True,"SAFE_ADJUSTMENT","Safe Cash Adjustment");s.close();tid=post_safe_cash_adjustment(emp["id"],float(b.get("amount") or 0),str(b.get("reference") or "Mobile Safe Cash adjustment"),str(b.get("notes") or ""),str(b.get("witness") or ""));return self._send(200,{"ok":True,"transaction_id":tid})
            if path=="/api/v1/cash-office/safe-count":
                self._need(emp,"cash");_manager_approval(s,emp,b,float(b.get("counted") or 0),True,"SAFE_COUNT","Safe Cash Count");s.close();cid=record_safe_cash_count(emp["id"],float(b.get("counted") or 0),str(b.get("notes") or ""));return self._send(200,{"ok":True,"count_id":cid})
            if path=="/api/v1/cash-office/bank-deposit":
                self._need(emp,"cash");_manager_approval(s,emp,b,0,True,"BANK_DEPOSIT","Prepare Bank Deposit");s.close();did=prepare_bank_deposit(emp["id"],[int(x) for x in (b.get("drop_ids") or [])],str(b.get("bag_id") or ""),str(b.get("bank_reference") or ""),str(b.get("notes") or ""));return self._send(200,{"ok":True,"bank_deposit_id":did})
            if path=="/api/v1/timeclock/clock-in":
                self._need(emp,"timeclock");existing=s.query(TimeEntry).filter_by(employee_id=emp["id"],status="OPEN").first()
                if existing:raise ValueError("You are already clocked in")
                e=TimeEntry(employee_id=emp["id"],clock_in=datetime.now(),status="OPEN",clock_in_node_id=device["node_id"],source="MOBILE",notes=str(b.get("notes") or ""));s.add(e);_audit(s,emp["id"],"MOBILE_CLOCK_IN",device["node_id"]);s.commit();return self._send(200,{"ok":True,"entry_id":e.id})
            if path=="/api/v1/timeclock/clock-out":
                self._need(emp,"timeclock");e=s.query(TimeEntry).filter_by(employee_id=emp["id"],status="OPEN").order_by(TimeEntry.id.desc()).first()
                if not e:raise ValueError("You are not clocked in")
                br=s.query(BreakEntry).filter_by(time_entry_id=e.id,ended_at=None).first()
                if br:raise ValueError("End the active break before clocking out")
                e.clock_out=datetime.now();e.clock_out_node_id=device["node_id"];e.status="CLOSED";_audit(s,emp["id"],"MOBILE_CLOCK_OUT",device["node_id"]);s.commit();return self._send(200,{"ok":True})
            if path=="/api/v1/timeclock/break-start":
                self._need(emp,"timeclock");e=s.query(TimeEntry).filter_by(employee_id=emp["id"],status="OPEN").order_by(TimeEntry.id.desc()).first()
                if not e:raise ValueError("Clock in before starting a break")
                if s.query(BreakEntry).filter_by(time_entry_id=e.id,ended_at=None).first():raise ValueError("A break is already active")
                br=BreakEntry(time_entry_id=e.id,employee_id=emp["id"],break_type=str(b.get("break_type") or "Break"),started_at=datetime.now(),notes=str(b.get("notes") or ""));s.add(br);_audit(s,emp["id"],"MOBILE_BREAK_START",br.break_type);s.commit();return self._send(200,{"ok":True,"break_id":br.id})
            if path=="/api/v1/timeclock/break-end":
                self._need(emp,"timeclock");e=s.query(TimeEntry).filter_by(employee_id=emp["id"],status="OPEN").order_by(TimeEntry.id.desc()).first()
                if not e:raise ValueError("You are not clocked in")
                br=s.query(BreakEntry).filter_by(time_entry_id=e.id,ended_at=None).order_by(BreakEntry.id.desc()).first()
                if not br:raise ValueError("No active break")
                br.ended_at=datetime.now();_audit(s,emp["id"],"MOBILE_BREAK_END",br.break_type);s.commit();return self._send(200,{"ok":True})
            if path.startswith("/api/v1/alerts/") and path.endswith("/ack"):
                self._need(emp,"alerts");aid=int(path.split('/')[-2]);a=s.get(Alert,aid)
                if not a:raise ValueError("Alert not found")
                a.acknowledged=True;_audit(s,emp["id"],"MOBILE_ALERT_ACK",f"Alert {aid}");s.commit();return self._send(200,{"ok":True})
            if path=="/api/v1/inventory/adjust":
                self._need(emp,"inventory");p=s.get(Product,int(b.get("product_id") or 0));
                if not p:raise ValueError("Product not found")
                current=int(p.quantity or 0)
                if "set_quantity" in b:
                    raw=b.get("set_quantity")
                    try:
                        value=float(raw)
                    except (TypeError,ValueError):
                        raise ValueError("Set quantity must be a whole number")
                    if not value.is_integer():raise ValueError("Set quantity must be a whole number")
                    new=int(value);change=new-current
                else:
                    raw=b.get("change",0)
                    try:
                        value=float(raw)
                    except (TypeError,ValueError):
                        raise ValueError("Adjustment must be a whole number")
                    if not value.is_integer():raise ValueError("Adjustment must be a whole number")
                    change=int(value);new=current+change
                if new<0:raise ValueError("Adjustment would make inventory negative")
                if new>100000000:raise ValueError("Inventory quantity is outside the supported range")
                reason=str(b.get("reason") or "Mobile adjustment").strip() or "Mobile adjustment";notes=str(b.get("notes") or "").strip()
                if change!=0:
                    p.quantity=new;s.add(StockAdjustment(product_id=p.id,employee_id=emp["id"],change=change,reason=reason,notes=notes));_audit(s,emp["id"],"MOBILE_STOCK_ADJUST",f"{p.sku} {change:+d} => {new} ({reason})");s.commit()
                return self._send(200,{"ok":True,"changed":change!=0,"change":change,"previous_quantity":current,"new_quantity":new,"product":_product_dict(s,p)})
            if path=="/api/v1/inventory/count":
                self._need(emp,"inventory");p=s.get(Product,int(b.get("product_id") or 0));
                if not p:raise ValueError("Product not found")
                counted=int(b.get("counted") or 0)
                if counted<0:raise ValueError("Count cannot be negative")
                expected=int(p.quantity);variance=counted-expected;p.quantity=counted
                s.add(InventoryCount(product_id=p.id,employee_id=emp["id"],expected_quantity=expected,counted_quantity=counted,variance=variance,reason=str(b.get("reason") or "Mobile Cycle Count"),notes=str(b.get("notes") or "")))
                if variance:s.add(StockAdjustment(product_id=p.id,employee_id=emp["id"],change=variance,reason="Mobile Cycle Count",notes=str(b.get("notes") or "")))
                _audit(s,emp["id"],"MOBILE_CYCLE_COUNT",f"{p.sku}: expected {expected}, counted {counted}, variance {variance:+d}");s.commit();return self._send(200,{"ok":True,"variance":variance,"product":_product_dict(s,p)})
            if path.startswith("/api/v1/purchase-orders/") and path.endswith("/receive"):
                self._need(emp,"purchasing");pid=int(path.split('/')[-2]);po=s.get(PurchaseOrder,pid)
                if not po or po.status in {"CANCELLED","RECEIVED","DRAFT"}:raise ValueError("This PO cannot be received in its current state")
                receipt=PurchaseReceipt(po_id=pid,receipt_number=str(b.get("receipt_number") or f"MOB-{datetime.now():%Y%m%d%H%M%S}"),packing_slip=str(b.get("packing_slip") or ""),received_by_id=emp["id"],notes=str(b.get("notes") or ""));s.add(receipt);s.flush()
                for row in b.get("lines") or []:
                    item=s.get(PurchaseItem,int(row.get("purchase_item_id") or 0))
                    if not item or item.po_id!=pid:continue
                    good=max(0,int(row.get("good") or 0));damaged=max(0,int(row.get("damaged") or 0));remaining=max(0,item.quantity-item.received_quantity)
                    if good+damaged>remaining:raise ValueError("Received quantity exceeds the PO remaining quantity")
                    item.received_quantity+=good+damaged;p=s.get(Product,item.product_id)
                    if p and good:
                        old=max(0,int(p.quantity));new=old+good
                        p.average_cost=((float(p.average_cost or p.cost or 0)*old)+(float(item.unit_cost)*good))/new if new else float(item.unit_cost)
                        p.last_cost=float(item.unit_cost);p.cost=float(item.unit_cost);p.quantity=new;p.last_received_at=datetime.now()
                    s.add(PurchaseReceiptItem(receipt_id=receipt.id,purchase_item_id=item.id,product_id=item.product_id,quantity_received=good,quantity_damaged=damaged,unit_cost=item.unit_cost,notes=str(row.get("notes") or "")))
                    if good:s.add(StockAdjustment(product_id=item.product_id,employee_id=emp["id"],change=good,reason=f"Mobile PO receipt {po.po_number or po.id}",notes=""))
                items=s.query(PurchaseItem).filter_by(po_id=pid).all();done=all(x.received_quantity>=x.quantity for x in items);anyrecv=any(x.received_quantity>0 for x in items)
                po.status="RECEIVED" if done else ("PARTIAL" if anyrecv else po.status);po.received_at=datetime.now() if done else None;po.updated_at=datetime.now();_audit(s,emp["id"],"MOBILE_PO_RECEIVE",f"Received against {po.po_number or po.id}; status {po.status}");s.commit();return self._send(200,{"ok":True,"receipt_id":receipt.id,"status":po.status})
            if path=="/api/v1/livestock":
                self._need(emp,"livestock");tag=str(b.get("tag") or "").strip()
                if not tag:raise ValueError("Livestock tag is required")
                if s.query(Livestock).filter_by(tag=tag).first():raise ValueError("That livestock tag already exists")
                x=Livestock(tag=tag,name=str(b.get("name") or ""),species=str(b.get("species") or ""),cost=float(b.get("cost") or 0),price=float(b.get("price") or 0),tank=str(b.get("tank") or ""),status=str(b.get("status") or "Intake"),supplier_name=str(b.get("supplier") or ""),quantity=max(1,int(b.get("quantity") or 1)),health_status=str(b.get("health") or "GOOD"),acclimation_status=str(b.get("acclimation") or "PENDING"),notes=str(b.get("notes") or ""),acquired_at=datetime.now(),updated_at=datetime.now());s.add(x);_audit(s,emp["id"],"MOBILE_LIVESTOCK_INTAKE",f"{tag} {x.name}");s.commit();return self._send(200,{"ok":True,"id":x.id})
            if path.startswith("/api/v1/livestock/") and path.endswith("/health"):
                self._need(emp,"livestock");lid=int(path.split('/')[-2]);x=s.get(Livestock,lid)
                if not x:raise ValueError("Livestock record not found")
                x.health_status=str(b.get("health") or x.health_status);x.last_health_check=datetime.now();x.notes=(x.notes+"\n" if x.notes else "")+f"[{datetime.now():%Y-%m-%d %H:%M}] Mobile health check by {emp['name']}: {str(b.get('notes') or '')}";x.updated_at=datetime.now();_audit(s,emp["id"],"MOBILE_LIVESTOCK_HEALTH",f"{x.tag}: {x.health_status}");s.commit();return self._send(200,{"ok":True})
            if path.startswith("/api/v1/work-orders/") and path.endswith("/complete"):
                self._need(emp,"maintenance");wid=int(path.split('/')[-2]);w=s.get(MaintenanceWorkOrder,wid)
                if not w:raise ValueError("Work order not found")
                if w.status=="COMPLETED":raise ValueError("Work order is already completed")
                w.status="COMPLETED";w.completed_by_id=emp["id"];w.completed_at=datetime.now();w.completion_notes=str(b.get("notes") or "");w.updated_at=datetime.now();_audit(s,emp["id"],"MOBILE_WORK_ORDER_COMPLETE",f"WO {w.id}: {w.title}");s.commit();return self._send(200,{"ok":True})
            if path=="/api/v1/customers":
                self._need(emp,"customers");name=str(b.get("name") or "").strip()
                if not name:raise ValueError("Customer name is required")
                c=Customer(name=name,phone=str(b.get("phone") or ""),email=str(b.get("email") or ""),notes=str(b.get("notes") or ""));s.add(c);s.flush();_audit(s,emp["id"],"MOBILE_CUSTOMER_CREATE",f"Created customer {c.name}");s.commit();return self._send(200,{"ok":True,"id":c.id})
            if path=="/api/v1/register/open-drawer":
                self._need(emp,"cash");_lock_cash_terminal(s,device["node_id"]);existing=s.query(CashSession).join(CashSessionTerminal,CashSessionTerminal.cash_session_id==CashSession.id).filter(CashSessionTerminal.node_id==device["node_id"],CashSession.status=="OPEN").first()
                if existing:raise ValueError("This mobile terminal already has an open drawer")
                opening=_finite_cash_amount(b.get("opening") or 0)
                if opening<0:raise ValueError("Opening cash cannot be negative")
                cs=CashSession(employee_id=emp["id"],opening=opening,status="OPEN",opened_at=datetime.now());s.add(cs);s.flush();s.add(CashSessionTerminal(cash_session_id=cs.id,node_id=device["node_id"],node_name=device["name"]));_audit(s,emp["id"],"MOBILE_DRAWER_OPEN",f"{device['node_id']} opening ${cs.opening:.2f}");s.commit();return self._send(200,{"ok":True,"drawer_id":cs.id})
            if path=="/api/v1/register/quote":
                self._need(emp,"pos");lines=b.get("items") or [];customer_id=int(b.get("customer_id") or 0) or None;discount_pct=_mobile_discount(b.get("discount_pct"));cart=_mobile_register_cart(s,lines)
                subtotal=sum(float(item["p"].price or 0)*item["qty"] for item in cart.values())
                settings=retail_settings(s);acct=s.query(CustomerAccount).filter_by(customer_id=customer_id).first() if customer_id else None;requested=max(0,int(b.get("redeem_points") or 0));eligible=max(0.0,subtotal*(1.0-discount_pct/100.0));used,value=normalize_redemption(requested,int(acct.loyalty_points or 0) if acct else 0,eligible,settings);totals=calculate_sale_totals(cart,discount_pct,settings,bool(acct.tax_exempt) if acct else False,value);earned=points_earned(totals.total,settings) if customer_id else 0
                return self._send(200,{"ok":True,"quote":{"subtotal":round(totals.subtotal,2),"discount":round(totals.discount,2),"loyalty_discount":value,"tax":round(totals.tax,2),"total":round(totals.total,2),"loyalty_redeemed":used,"loyalty_earned":earned,"checkout_idempotency":True}})
            if path=="/api/v1/register/checkout":
                self._need(emp,"pos");submission=None;key=b.get("idempotency_key")
                if key is not None:
                    try:key=str(uuid.UUID(key))
                    except (ValueError,TypeError,AttributeError):raise ValueError("Invalid checkout request key")
                    fingerprint=hashlib.sha256(json.dumps(b,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')).hexdigest()
                    inserted=s.execute(text('INSERT INTO mobile_checkout_submissions (idempotency_key, request_fingerprint, node_id, employee_id, response_json) VALUES (:key, :fingerprint, :node_id, :employee_id, :response) ON CONFLICT (idempotency_key) DO NOTHING'),{'key':key,'fingerprint':fingerprint,'node_id':device['node_id'],'employee_id':emp['id'],'response':''}).rowcount
                    submission=s.get(MobileCheckoutSubmission,key)
                    if inserted==0:
                        if not submission or submission.node_id!=device['node_id'] or submission.employee_id!=emp['id'] or submission.request_fingerprint!=fingerprint:raise ValueError("Checkout request key was already used for a different request")
                        if not submission.sale_id or not submission.response_json:raise ValueError("Sale outcome is unavailable; verify the sale before retrying")
                        return self._send(200,json.loads(submission.response_json))
                    if inserted!=1 or not submission:raise ValueError("Checkout request could not be recorded")
                lines=b.get("items") or []
                if not lines:raise ValueError("Cart is empty")
                payment=str(b.get("payment_method") or "CARD_EXTERNAL").upper();customer_id=int(b.get("customer_id") or 0) or None;discount_pct=_mobile_discount(b.get("discount_pct"))
                customer=s.get(Customer,customer_id) if customer_id else None
                if customer_id and (not customer or customer.name=="Walk-In Customer"):raise ValueError("Selected customer account is unavailable")
                cart=_mobile_register_cart(s,lines);prepared=[(item["p"],item["qty"],float(item["p"].price)) for item in cart.values()]
                subtotal=sum(price*qty for _,qty,price in prepared)
                settings=retail_settings(s);acct=None;requested_points=max(0,int(b.get("redeem_points") or 0));redeemed_points=0;loyalty_discount=0.0
                if customer_id:
                    aq=s.query(CustomerAccount).filter_by(customer_id=customer_id);acct=aq.with_for_update().first() if hasattr(aq,'with_for_update') else aq.first()
                    if acct is None:acct=CustomerAccount(customer_id=customer_id,loyalty_points=0,store_credit=0,tier='Member');s.add(acct);s.flush()
                    eligible=max(0.0,subtotal*(1.0-discount_pct/100.0));redeemed_points,loyalty_discount=normalize_redemption(requested_points,int(acct.loyalty_points or 0),eligible,settings)
                totals=calculate_sale_totals(cart,discount_pct,settings,bool(acct.tax_exempt) if acct else False,loyalty_discount);subtotal=float(totals.subtotal);tax=round(float(totals.tax),2);total=round(float(totals.total),2);discount=round(float(totals.discount),2);earned_points=points_earned(total,settings) if customer_id else 0
                cs=None
                if payment=="CASH":
                    cs=s.query(CashSession).join(CashSessionTerminal,CashSessionTerminal.cash_session_id==CashSession.id).filter(CashSessionTerminal.node_id==device["node_id"],CashSession.status=="OPEN").first()
                    if not cs:raise ValueError("Open a mobile drawer before accepting cash")
                    cs=_lock_open_cash_session(s,cs.id)
                tender=_finite_cash_amount(b["tendered"] if "tendered" in b and b.get("tendered") is not None else total)
                if tender<0:raise ValueError("Cash tendered cannot be negative")
                if payment=="CASH" and tender+0.001<total:raise ValueError("Cash tendered is less than the amount due")
                for p,qty,_ in sorted(prepared,key=lambda item:item[0].id):
                    reserved=s.query(Product).filter(Product.id==p.id,Product.quantity>=qty).update({Product.quantity:Product.quantity-qty},synchronize_session=False)
                    if reserved!=1:raise ValueError(f"Not enough stock for {p.name}")
                sale=Sale(employee_id=emp["id"],customer_id=customer_id,subtotal=subtotal,discount=discount,tax=tax,total=total,tendered=tender,change_due=max(0,tender-total),payment_method=payment,status="COMPLETED",created_at=datetime.now(),loyalty_points_earned=earned_points,loyalty_points_redeemed=redeemed_points,loyalty_discount=loyalty_discount);s.add(sale);s.flush()
                for p,qty,price in prepared:s.add(SaleItem(sale_id=sale.id,product_id=p.id,quantity=qty,unit_price=price,discount=discount*(price*qty/subtotal) if subtotal else 0))
                if acct:
                    # Same transaction as the sale: points cannot be redeemed twice or awarded without a recorded sale.
                    if redeemed_points:
                        if int(acct.loyalty_points or 0)<redeemed_points:raise ValueError("Loyalty balance changed; reopen the customer and reward")
                        acct.loyalty_points=int(acct.loyalty_points or 0)-redeemed_points;s.add(LoyaltyTransaction(customer_id=customer_id,employee_id=emp["id"],sale_id=sale.id,transaction_type="REDEEM",points_change=-redeemed_points,balance_after=acct.loyalty_points,dollar_value=loyalty_discount,reference=f"Mobile sale #{sale.id}",notes=device["node_id"]))
                    if earned_points:
                        acct.loyalty_points=int(acct.loyalty_points or 0)+earned_points;s.add(LoyaltyTransaction(customer_id=customer_id,employee_id=emp["id"],sale_id=sale.id,transaction_type="EARN",points_change=earned_points,balance_after=acct.loyalty_points,dollar_value=0,reference=f"Mobile sale #{sale.id}",notes=device["node_id"]))
                    acct.tier=tier_for_points(acct.loyalty_points,settings)
                if payment=="CASH":
                    change=max(0,tender-total);s.add(CashTenderAudit(sale_id=sale.id,cash_session_id=cs.id,employee_id=emp["id"],amount_due=total,tendered=tender,expected_change=change,actual_change=change,net_cash=total,variance=0,note="Mobile register"))
                else:
                    external=str(b.get("external_id") or "").strip()
                    if not external:raise ValueError("External card/payment reference is required")
                    s.add(PaymentRecord(sale_id=sale.id,provider="Mobile External Terminal",status="APPROVED",amount=total,request_id=f"MOB-{sale.id}",external_id=external,auth_code=str(b.get("auth_code") or ""),message="Approved outside Aqua Labs; no card data stored"))
                response={"ok":True,"sale_id":sale.id,"subtotal":subtotal,"discount":discount,"loyalty_discount":loyalty_discount,"tax":tax,"total":total,"change_due":sale.change_due,"loyalty_redeemed":redeemed_points,"loyalty_earned":earned_points,"loyalty_balance":int(acct.loyalty_points or 0) if acct else 0}
                if submission:submission.sale_id=sale.id;submission.response_json=json.dumps(response,separators=(',',':'))
                _audit(s,emp["id"],"MOBILE_SALE",f"Sale {sale.id} ${total:.2f} {payment} on {device['node_id']}; loyalty -{redeemed_points} +{earned_points}");s.commit();return self._send(200,response)
            if path=="/api/v1/register/close-drawer":
                self._need(emp,"cash");cs=s.query(CashSession).join(CashSessionTerminal,CashSessionTerminal.cash_session_id==CashSession.id).filter(CashSessionTerminal.node_id==device["node_id"],CashSession.status=="OPEN").order_by(CashSession.id.desc()).first()
                if not cs:raise ValueError("No open mobile drawer")
                cs=_lock_open_cash_session(s,cs.id)
                metrics=drawer_metrics(s,cs);expected=float(metrics["expected"]);counted=_finite_cash_amount(b.get("counted") or 0)
                if counted<0:raise ValueError("Cash count cannot be negative")
                cs.expected=expected;cs.closing=counted;cs.variance=counted-expected;cs.status="CLOSED";cs.closed_at=datetime.now();_audit(s,emp["id"],"MOBILE_DRAWER_CLOSE",f"{device['node_id']} variance ${cs.variance:.2f}; drops ${metrics['drop_total']:.2f}; safe loans ${metrics['safe_cash_loan_total']:.2f}; safe returns ${metrics['safe_cash_return_total']:.2f}; cash refunds ${metrics['cash_refund_total']:.2f}");s.commit();return self._send(200,{"ok":True,"expected":expected,"counted":counted,"variance":cs.variance,"safe_drop_total":metrics["drop_total"],"safe_cash_loans":metrics["safe_cash_loan_total"],"safe_cash_returns":metrics["safe_cash_return_total"],"cash_refunds":metrics["cash_refund_total"]})
        return self._error(404,"Unknown mobile API endpoint")


class MobileServer(ThreadingHTTPServer):
    daemon_threads=True;allow_reuse_address=True


def run_mobile_server(host="0.0.0.0",port=DEFAULT_PORT,ready_event=None):
    srv=MobileServer((host,int(port)),MobileHandler)
    if ready_event:ready_event.set()
    _LOG.info("DPN Aqua Labs Mobile API listening on %s:%s",host,port)
    try:srv.serve_forever(poll_interval=.5)
    finally:srv.server_close()


def start_mobile_server_thread(host="0.0.0.0",port=DEFAULT_PORT):
    ready=threading.Event();t=threading.Thread(target=run_mobile_server,args=(host,port,ready),daemon=True,name="DPN-Mobile-API");t.start();ready.wait(3);return t
