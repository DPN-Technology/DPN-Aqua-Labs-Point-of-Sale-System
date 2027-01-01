import logging
import os
from pathlib import Path
from datetime import datetime
from sqlalchemy import create_engine, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, LargeBinary, event, text, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


_LOG = logging.getLogger(__name__)
# Store mutable application data in the current user's AppData directory.
# The installed application may live under Program Files, which is not writable
# by normal users. Keeping the database here prevents first-launch crashes.
APP_DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DPN Aqua Labs"
APP_DATA.mkdir(parents=True, exist_ok=True)
DB = APP_DATA / "dpn_aqua_labs.db"

def _database_settings():
    if os.environ.get("DPN_FORCE_LOCAL_DATABASE")=="1": return {"mode":"local"}
    try:
        from .config import load
        cfg=load(); net=cfg.get("network",{})
    except Exception:
        net={"mode":"local"}
    return net

def _database_url():
    net=_database_settings(); mode=str(net.get("mode") or "local")
    if mode in {"local","embedded_hub"}: return f"sqlite:///{DB}"
    if mode == "embedded_client": return "sqlite://"
    try:
        from .secrets import load_database_secret
        secret=load_database_secret()
    except Exception:
        secret={}
    from urllib.parse import quote_plus
    user=quote_plus(str(net.get("username") or secret.get("username") or "dpn_aqua"))
    password=quote_plus(str(secret.get("password") or net.get("password") or ""))
    host=str(net.get("host") or "127.0.0.1")
    port=int(net.get("port") or 5432)
    database=quote_plus(str(net.get("database") or "dpn_aqua_labs"))
    sslmode=str(net.get("sslmode") or "prefer")
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{database}?sslmode={sslmode}"

_net_settings=_database_settings()
_NETWORK_KIND=str(_net_settings.get("mode") or "local")
DATABASE_URL=_database_url()
DATABASE_MODE="network" if _NETWORK_KIND in {"network","embedded_hub","embedded_client"} else "local"
_engine_kwargs={"future":True,"pool_pre_ping":True}
if _NETWORK_KIND == "embedded_client":
    # Persistent Hub transport already detects broken channels on use. Avoid an
    # extra SELECT 1 network round-trip every time a short-lived ORM Session
    # checks a connection out of the pool. Recycle periodically instead.
    _engine_kwargs["pool_pre_ping"]=False
    _engine_kwargs["pool_recycle"]=300
    from .secrets import load_database_secret
    from .remote_sqlite import RemoteConnection
    _secret=load_database_secret(); _hub_key=str(_secret.get("password") or _net_settings.get("hub_key") or "")
    _hub_host=str(_net_settings.get("host") or "127.0.0.1"); _hub_port=int(_net_settings.get("port") or 47822)
    if not _hub_key:
        raise RuntimeError("This workstation is paired for the built-in Store Hub, but its secure pairing key is missing. Pair the workstation again.")
    _engine_kwargs["creator"]=lambda: RemoteConnection(_hub_host,_hub_port,_hub_key)
elif _NETWORK_KIND in {"local","embedded_hub"}:
    _engine_kwargs["connect_args"]={"check_same_thread":False,"timeout":30}
elif DATABASE_URL.startswith("postgresql"):
    _engine_kwargs["connect_args"]={"connect_timeout":5}
engine=create_engine(DATABASE_URL,**_engine_kwargs)
Session=sessionmaker(bind=engine,expire_on_commit=False)

class Base(DeclarativeBase): pass
class Employee(Base):
    __tablename__="employees"; id:Mapped[int]=mapped_column(primary_key=True); username:Mapped[str]=mapped_column(String(80),unique=True); name:Mapped[str]=mapped_column(String(160)); pin:Mapped[str]=mapped_column(String(20),default=""); pin_hash:Mapped[str]=mapped_column(String(512),default=""); role:Mapped[str]=mapped_column(String(40)); active:Mapped[bool]=mapped_column(Boolean,default=True)
class Product(Base):
    __tablename__="products"
    id:Mapped[int]=mapped_column(primary_key=True)
    sku:Mapped[str]=mapped_column(String(80),unique=True)
    barcode:Mapped[str]=mapped_column(String(80),unique=True)
    name:Mapped[str]=mapped_column(String(200))
    category:Mapped[str]=mapped_column(String(80))
    cost:Mapped[float]=mapped_column(Float,default=0)
    price:Mapped[float]=mapped_column(Float,default=0)
    quantity:Mapped[int]=mapped_column(Integer,default=0)
    reorder_point:Mapped[int]=mapped_column(Integer,default=0)
    taxable:Mapped[bool]=mapped_column(Boolean,default=True)
    # v2.13 inventory planning / location / supplier fields.
    preferred_supplier_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    vendor_sku:Mapped[str]=mapped_column(String(120),default="")
    stock_location:Mapped[str]=mapped_column(String(120),default="")
    bin_location:Mapped[str]=mapped_column(String(80),default="")
    safety_stock:Mapped[int]=mapped_column(Integer,default=0)
    max_stock:Mapped[int]=mapped_column(Integer,default=0)
    average_cost:Mapped[float]=mapped_column(Float,default=0)
    last_cost:Mapped[float]=mapped_column(Float,default=0)
    last_received_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    active:Mapped[bool]=mapped_column(Boolean,default=True)
class Customer(Base):
    __tablename__="customers"; id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(200)); phone:Mapped[str]=mapped_column(String(60),default=""); email:Mapped[str]=mapped_column(String(200),default=""); notes:Mapped[str]=mapped_column(Text,default="")
class Sale(Base):
    __tablename__="sales"
    id:Mapped[int]=mapped_column(primary_key=True)
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    customer_id:Mapped[int|None]=mapped_column(ForeignKey("customers.id"),nullable=True)
    subtotal:Mapped[float]=mapped_column(Float,default=0)
    discount:Mapped[float]=mapped_column(Float,default=0)
    tax:Mapped[float]=mapped_column(Float,default=0)
    total:Mapped[float]=mapped_column(Float,default=0)
    tendered:Mapped[float]=mapped_column(Float,default=0)
    change_due:Mapped[float]=mapped_column(Float,default=0)
    payment_method:Mapped[str]=mapped_column(String(40))
    status:Mapped[str]=mapped_column(String(30),default="COMPLETED")
    return_status:Mapped[str]=mapped_column(String(30),default="NONE")
    loyalty_points_earned:Mapped[int]=mapped_column(Integer,default=0)
    loyalty_points_redeemed:Mapped[int]=mapped_column(Integer,default=0)
    loyalty_discount:Mapped[float]=mapped_column(Float,default=0)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
class SaleItem(Base):
    __tablename__="sale_items"; id:Mapped[int]=mapped_column(primary_key=True); sale_id:Mapped[int]=mapped_column(ForeignKey("sales.id")); product_id:Mapped[int]=mapped_column(ForeignKey("products.id")); quantity:Mapped[int]=mapped_column(Integer); unit_price:Mapped[float]=mapped_column(Float); discount:Mapped[float]=mapped_column(Float,default=0)

class PaymentRecord(Base):
    """Payment authorization metadata; never stores card numbers or track data."""
    __tablename__="payment_records"
    id:Mapped[int]=mapped_column(primary_key=True)
    sale_id:Mapped[int]=mapped_column(ForeignKey("sales.id"),unique=True)
    provider:Mapped[str]=mapped_column(String(100),default="")
    status:Mapped[str]=mapped_column(String(40),default="APPROVED")
    amount:Mapped[float]=mapped_column(Float,default=0)
    request_id:Mapped[str]=mapped_column(String(100),default="")
    external_id:Mapped[str]=mapped_column(String(160),default="")
    auth_code:Mapped[str]=mapped_column(String(100),default="")
    message:Mapped[str]=mapped_column(String(300),default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class MobileCheckoutSubmission(Base):
    __tablename__="mobile_checkout_submissions"
    idempotency_key:Mapped[str]=mapped_column(String(36),primary_key=True)
    request_fingerprint:Mapped[str]=mapped_column(String(64))
    node_id:Mapped[str]=mapped_column(String(200))
    employee_id:Mapped[int]=mapped_column(ForeignKey("employees.id"))
    sale_id:Mapped[int|None]=mapped_column(ForeignKey("sales.id"),nullable=True,unique=True)
    response_json:Mapped[str]=mapped_column(Text,default="")

class Return(Base):
    __tablename__="returns"
    id:Mapped[int]=mapped_column(primary_key=True)
    sale_id:Mapped[int]=mapped_column(ForeignKey("sales.id"))
    amount:Mapped[float]=mapped_column(Float)
    reason:Mapped[str]=mapped_column(Text)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    # v2.16 controlled returns/exchanges metadata. Existing legacy rows remain valid.
    return_number:Mapped[str]=mapped_column(String(80),default="")
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    customer_id:Mapped[int|None]=mapped_column(ForeignKey("customers.id"),nullable=True)
    return_type:Mapped[str]=mapped_column(String(40),default="RETURN")
    refund_method:Mapped[str]=mapped_column(String(40),default="Original Tender")
    original_payment_method:Mapped[str]=mapped_column(String(40),default="")
    status:Mapped[str]=mapped_column(String(30),default="COMPLETED")
    manager_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    exchange_sale_id:Mapped[int|None]=mapped_column(ForeignKey("sales.id"),nullable=True)
    notes:Mapped[str]=mapped_column(Text,default="")

class ReturnItem(Base):
    __tablename__="return_items"
    id:Mapped[int]=mapped_column(primary_key=True)
    return_id:Mapped[int]=mapped_column(ForeignKey("returns.id"))
    sale_item_id:Mapped[int]=mapped_column(ForeignKey("sale_items.id"))
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"))
    quantity:Mapped[int]=mapped_column(Integer,default=1)
    unit_price:Mapped[float]=mapped_column(Float,default=0)
    refund_amount:Mapped[float]=mapped_column(Float,default=0)
    disposition:Mapped[str]=mapped_column(String(40),default="RESTOCK")
    reason:Mapped[str]=mapped_column(String(200),default="Customer return")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class ReturnPaymentRecord(Base):
    """Refund metadata. Never stores card number, magnetic stripe or CVV."""
    __tablename__="return_payment_records"
    id:Mapped[int]=mapped_column(primary_key=True)
    return_id:Mapped[int]=mapped_column(ForeignKey("returns.id"),unique=True)
    method:Mapped[str]=mapped_column(String(40),default="Original Tender")
    provider:Mapped[str]=mapped_column(String(100),default="")
    status:Mapped[str]=mapped_column(String(40),default="COMPLETED")
    amount:Mapped[float]=mapped_column(Float,default=0)
    external_id:Mapped[str]=mapped_column(String(160),default="")
    auth_code:Mapped[str]=mapped_column(String(100),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class LivestockGuaranteeClaim(Base):
    __tablename__="livestock_guarantee_claims"
    id:Mapped[int]=mapped_column(primary_key=True)
    claim_number:Mapped[str]=mapped_column(String(80),unique=True)
    sale_id:Mapped[int]=mapped_column(ForeignKey("sales.id"))
    return_id:Mapped[int|None]=mapped_column(ForeignKey("returns.id"),nullable=True)
    livestock_id:Mapped[int|None]=mapped_column(ForeignKey("livestock.id"),nullable=True)
    customer_id:Mapped[int|None]=mapped_column(ForeignKey("customers.id"),nullable=True)
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    status:Mapped[str]=mapped_column(String(40),default="OPEN")
    resolution:Mapped[str]=mapped_column(String(80),default="")
    amount:Mapped[float]=mapped_column(Float,default=0)
    reason:Mapped[str]=mapped_column(Text,default="")
    water_temp:Mapped[float|None]=mapped_column(Float,nullable=True)
    water_ph:Mapped[float|None]=mapped_column(Float,nullable=True)
    ammonia_ppm:Mapped[float|None]=mapped_column(Float,nullable=True)
    nitrite_ppm:Mapped[float|None]=mapped_column(Float,nullable=True)
    nitrate_ppm:Mapped[float|None]=mapped_column(Float,nullable=True)
    salinity:Mapped[float|None]=mapped_column(Float,nullable=True)
    evidence_path:Mapped[str]=mapped_column(Text,default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    resolved_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
class PurchaseOrder(Base):
    __tablename__="purchase_orders"
    id:Mapped[int]=mapped_column(primary_key=True)
    supplier:Mapped[str]=mapped_column(String(200))
    supplier_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    po_number:Mapped[str]=mapped_column(String(80),default="")
    status:Mapped[str]=mapped_column(String(40),default="DRAFT")
    total:Mapped[float]=mapped_column(Float,default=0)
    subtotal:Mapped[float]=mapped_column(Float,default=0)
    freight:Mapped[float]=mapped_column(Float,default=0)
    tax:Mapped[float]=mapped_column(Float,default=0)
    discount:Mapped[float]=mapped_column(Float,default=0)
    vendor_reference:Mapped[str]=mapped_column(String(120),default="")
    expected_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    ordered_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    received_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    created_by_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    approved_by_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    approved_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
class PurchaseItem(Base):
    __tablename__="purchase_items"
    id:Mapped[int]=mapped_column(primary_key=True)
    po_id:Mapped[int]=mapped_column(ForeignKey("purchase_orders.id"))
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"))
    quantity:Mapped[int]=mapped_column(Integer)
    received_quantity:Mapped[int]=mapped_column(Integer,default=0)
    unit_cost:Mapped[float]=mapped_column(Float)
    vendor_sku:Mapped[str]=mapped_column(String(120),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
class CashSession(Base):
    __tablename__="cash_sessions"; id:Mapped[int]=mapped_column(primary_key=True); employee_id:Mapped[int]=mapped_column(ForeignKey("employees.id")); opening:Mapped[float]=mapped_column(Float); closing:Mapped[float|None]=mapped_column(Float,nullable=True); expected:Mapped[float|None]=mapped_column(Float,nullable=True); variance:Mapped[float|None]=mapped_column(Float,nullable=True); status:Mapped[str]=mapped_column(String(30),default="OPEN"); opened_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now); closed_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
class Audit(Base):
    __tablename__="audit"; id:Mapped[int]=mapped_column(primary_key=True); employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True); action:Mapped[str]=mapped_column(String(200)); details:Mapped[str]=mapped_column(Text); created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
class Livestock(Base):
    __tablename__="livestock"
    id:Mapped[int]=mapped_column(primary_key=True)
    tag:Mapped[str]=mapped_column(String(80),unique=True)
    name:Mapped[str]=mapped_column(String(200))
    species:Mapped[str]=mapped_column(String(160))
    cost:Mapped[float]=mapped_column(Float)
    price:Mapped[float]=mapped_column(Float)
    tank:Mapped[str]=mapped_column(String(100))
    status:Mapped[str]=mapped_column(String(60))
    supplier_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    supplier_name:Mapped[str]=mapped_column(String(200),default="")
    vendor_reference:Mapped[str]=mapped_column(String(120),default="")
    acquired_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    quarantine_start:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    quarantine_end:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    health_status:Mapped[str]=mapped_column(String(60),default="GOOD")
    acclimation_status:Mapped[str]=mapped_column(String(60),default="COMPLETE")
    size_label:Mapped[str]=mapped_column(String(80),default="")
    sex:Mapped[str]=mapped_column(String(40),default="Unknown")
    quantity:Mapped[int]=mapped_column(Integer,default=1)
    notes:Mapped[str]=mapped_column(Text,default="")
    disposition_reason:Mapped[str]=mapped_column(Text,default="")
    last_health_check:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
class Tank(Base):
    __tablename__="tanks"
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(100),unique=True)
    location:Mapped[str]=mapped_column(String(200),default="")
    status:Mapped[str]=mapped_column(String(40),default="NORMAL")
    tank_type:Mapped[str]=mapped_column(String(80),default="Display")
    capacity_gallons:Mapped[float]=mapped_column(Float,default=0)
    dimensions:Mapped[str]=mapped_column(String(120),default="")
    lighting:Mapped[str]=mapped_column(String(240),default="")
    filtration:Mapped[str]=mapped_column(String(240),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    active:Mapped[bool]=mapped_column(Boolean,default=True)
class Reading(Base):
    __tablename__="readings"
    id:Mapped[int]=mapped_column(primary_key=True)
    tank_id:Mapped[int]=mapped_column(ForeignKey("tanks.id"))
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    temperature:Mapped[float]=mapped_column(Float)
    ph:Mapped[float]=mapped_column(Float)
    salinity:Mapped[float]=mapped_column(Float)
    water_level:Mapped[float]=mapped_column(Float)
    orp_mv:Mapped[float|None]=mapped_column(Float,nullable=True)
    ec_us_cm:Mapped[float|None]=mapped_column(Float,nullable=True)
    tds_ppm:Mapped[float|None]=mapped_column(Float,nullable=True)
    dissolved_oxygen_mg_l:Mapped[float|None]=mapped_column(Float,nullable=True)
    dissolved_oxygen_percent:Mapped[float|None]=mapped_column(Float,nullable=True)
    flow_rate_gph:Mapped[float|None]=mapped_column(Float,nullable=True)
    flow_total_gallons:Mapped[float|None]=mapped_column(Float,nullable=True)
    leak_detected:Mapped[bool]=mapped_column(Boolean,default=False)
    salinity_psu:Mapped[float|None]=mapped_column(Float,nullable=True)
    controller_id:Mapped[str]=mapped_column(String(120),default="")
    firmware_version:Mapped[str]=mapped_column(String(60),default="")
    rssi_dbm:Mapped[float|None]=mapped_column(Float,nullable=True)
    supply_voltage:Mapped[float|None]=mapped_column(Float,nullable=True)
    sensor_faults:Mapped[str]=mapped_column(Text,default="")
    raw_payload:Mapped[str]=mapped_column(Text,default="")
    source:Mapped[str]=mapped_column(String(40),default="HARDWARE")
    notes:Mapped[str]=mapped_column(Text,default="")
    corrected_by_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

    @property
    def flow(self):
        return self.flow_rate_gph

    @property
    def orp(self):
        return self.orp_mv

class Device(Base):
    __tablename__="devices"
    id:Mapped[int]=mapped_column(primary_key=True)
    tank_id:Mapped[int|None]=mapped_column(ForeignKey("tanks.id"),nullable=True)
    name:Mapped[str]=mapped_column(String(160))
    device_type:Mapped[str]=mapped_column(String(80))
    topic:Mapped[str]=mapped_column(String(255),unique=True)
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    online:Mapped[bool]=mapped_column(Boolean,default=False)
    last_seen:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    controller_id:Mapped[str]=mapped_column(String(120),default="")
    firmware_version:Mapped[str]=mapped_column(String(60),default="")
    ip_address:Mapped[str]=mapped_column(String(80),default="")
    mac_address:Mapped[str]=mapped_column(String(80),default="")
    rssi_dbm:Mapped[float|None]=mapped_column(Float,nullable=True)
    supply_voltage:Mapped[float|None]=mapped_column(Float,nullable=True)
    sensor_capabilities:Mapped[str]=mapped_column(Text,default="")
    sensor_health_json:Mapped[str]=mapped_column(Text,default="")
    last_fault:Mapped[str]=mapped_column(Text,default="")

class SensorMeasurement(Base):
    __tablename__="sensor_measurements"
    id:Mapped[int]=mapped_column(primary_key=True)
    tank_id:Mapped[int]=mapped_column(ForeignKey("tanks.id"))
    device_id:Mapped[int|None]=mapped_column(ForeignKey("devices.id"),nullable=True)
    controller_id:Mapped[str]=mapped_column(String(120),default="")
    metric:Mapped[str]=mapped_column(String(80))
    value:Mapped[float]=mapped_column(Float)
    unit:Mapped[str]=mapped_column(String(40),default="")
    quality:Mapped[str]=mapped_column(String(40),default="GOOD")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class SensorCalibration(Base):
    __tablename__="sensor_calibrations"
    id:Mapped[int]=mapped_column(primary_key=True)
    device_id:Mapped[int|None]=mapped_column(ForeignKey("devices.id"),nullable=True)
    tank_id:Mapped[int|None]=mapped_column(ForeignKey("tanks.id"),nullable=True)
    controller_id:Mapped[str]=mapped_column(String(120),default="")
    sensor_type:Mapped[str]=mapped_column(String(80))
    calibration_point:Mapped[str]=mapped_column(String(80),default="")
    reference_value:Mapped[float|None]=mapped_column(Float,nullable=True)
    result:Mapped[str]=mapped_column(String(40),default="RECORDED")
    notes:Mapped[str]=mapped_column(Text,default="")
    performed_by_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    performed_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class Threshold(Base):
    __tablename__="thresholds"
    id:Mapped[int]=mapped_column(primary_key=True)
    tank_id:Mapped[int]=mapped_column(ForeignKey("tanks.id"))
    metric:Mapped[str]=mapped_column(String(60))
    low_warning:Mapped[float|None]=mapped_column(Float,nullable=True)
    high_warning:Mapped[float|None]=mapped_column(Float,nullable=True)
    low_critical:Mapped[float|None]=mapped_column(Float,nullable=True)
    high_critical:Mapped[float|None]=mapped_column(Float,nullable=True)
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)

class RolePermission(Base):
    __tablename__="role_permissions"
    id:Mapped[int]=mapped_column(primary_key=True)
    role:Mapped[str]=mapped_column(String(40))
    permission:Mapped[str]=mapped_column(String(100))
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)

class DeviceCredential(Base):
    __tablename__="device_credentials"
    id:Mapped[int]=mapped_column(primary_key=True)
    device_id:Mapped[int]=mapped_column(ForeignKey("devices.id"))
    username:Mapped[str]=mapped_column(String(120),default="")
    credential_ref:Mapped[str]=mapped_column(String(255),default="")
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)

class BackupRecord(Base):
    __tablename__="backup_records"
    id:Mapped[int]=mapped_column(primary_key=True)
    path:Mapped[str]=mapped_column(String(500))
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    result:Mapped[str]=mapped_column(String(40))
    notes:Mapped[str]=mapped_column(Text,default="")

class NotificationEndpoint(Base):
    __tablename__="notification_endpoints"
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(120))
    endpoint_type:Mapped[str]=mapped_column(String(40))  # EMAIL/PUSH/WEBHOOK
    destination:Mapped[str]=mapped_column(String(500))
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)

class Maintenance(Base):
    __tablename__="maintenance"
    id:Mapped[int]=mapped_column(primary_key=True)
    device_id:Mapped[int]=mapped_column(ForeignKey("devices.id"))
    title:Mapped[str]=mapped_column(String(200))
    due_at:Mapped[datetime]=mapped_column(DateTime)
    status:Mapped[str]=mapped_column(String(40),default="OPEN")
    notes:Mapped[str]=mapped_column(Text,default="")

class MaintenanceSchedule(Base):
    """Recurring preventive-maintenance definition.

    Tank schedules are authoritative and generate immutable work-order history.
    `auto_key` identifies the standard per-tank templates so adding/removing tanks
    can self-heal without duplicating schedules.
    """
    __tablename__="maintenance_schedules"
    id:Mapped[int]=mapped_column(primary_key=True)
    tank_id:Mapped[int|None]=mapped_column(ForeignKey("tanks.id"),nullable=True)
    device_id:Mapped[int|None]=mapped_column(ForeignKey("devices.id"),nullable=True)
    auto_key:Mapped[str]=mapped_column(String(120),default="")
    title:Mapped[str]=mapped_column(String(220))
    frequency:Mapped[str]=mapped_column(String(30),default="WEEKLY")
    interval_count:Mapped[int]=mapped_column(Integer,default=1)
    due_time:Mapped[str]=mapped_column(String(10),default="09:00")
    procedure:Mapped[str]=mapped_column(Text,default="")
    priority:Mapped[str]=mapped_column(String(30),default="NORMAL")
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    next_due_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class MaintenanceWorkOrder(Base):
    """Generated/one-off maintenance work order. Rows are retained as history."""
    __tablename__="maintenance_work_orders"
    id:Mapped[int]=mapped_column(primary_key=True)
    schedule_id:Mapped[int|None]=mapped_column(ForeignKey("maintenance_schedules.id"),nullable=True)
    tank_id:Mapped[int|None]=mapped_column(ForeignKey("tanks.id"),nullable=True)
    device_id:Mapped[int|None]=mapped_column(ForeignKey("devices.id"),nullable=True)
    tank_name:Mapped[str]=mapped_column(String(160),default="")
    asset_name:Mapped[str]=mapped_column(String(180),default="")
    title:Mapped[str]=mapped_column(String(220))
    frequency:Mapped[str]=mapped_column(String(30),default="ONE-TIME")
    priority:Mapped[str]=mapped_column(String(30),default="NORMAL")
    due_at:Mapped[datetime]=mapped_column(DateTime)
    status:Mapped[str]=mapped_column(String(50),default="OPEN")
    assigned_employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    procedure:Mapped[str]=mapped_column(Text,default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    completion_notes:Mapped[str]=mapped_column(Text,default="")
    completed_by_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    completed_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    generated_automatically:Mapped[bool]=mapped_column(Boolean,default=False)
    occurrence_key:Mapped[str]=mapped_column(String(180),unique=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class EquipmentCommand(Base):
    __tablename__="equipment_commands"
    id:Mapped[int]=mapped_column(primary_key=True)
    device_id:Mapped[int]=mapped_column(ForeignKey("devices.id"))
    command:Mapped[str]=mapped_column(String(120))
    payload:Mapped[str]=mapped_column(Text)
    result:Mapped[str]=mapped_column(String(40),default="QUEUED")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class AutomationRule(Base):
    __tablename__="automation_rules"
    id:Mapped[int]=mapped_column(primary_key=True)
    tank_id:Mapped[int|None]=mapped_column(ForeignKey("tanks.id"),nullable=True)
    name:Mapped[str]=mapped_column(String(160))
    condition:Mapped[str]=mapped_column(Text)
    action:Mapped[str]=mapped_column(Text)
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)

class Alert(Base):
    __tablename__="alerts"; id:Mapped[int]=mapped_column(primary_key=True); tank_id:Mapped[int|None]=mapped_column(ForeignKey("tanks.id"),nullable=True); severity:Mapped[str]=mapped_column(String(30)); message:Mapped[str]=mapped_column(Text); acknowledged:Mapped[bool]=mapped_column(Boolean,default=False); created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class ApprovalRequest(Base):
    """Manager approval queue shared by desktop/mobile operations.

    Approval rows are immutable business records except for their decision/consume
    lifecycle.  They intentionally store a sanitized JSON snapshot instead of
    credentials or payment data.
    """
    __tablename__="approval_requests"
    id:Mapped[int]=mapped_column(primary_key=True)
    request_type:Mapped[str]=mapped_column(String(80),default="MANAGER_ACTION")
    title:Mapped[str]=mapped_column(String(220),default="Manager approval")
    requested_by_id:Mapped[int]=mapped_column(ForeignKey("employees.id"))
    terminal_node_id:Mapped[str]=mapped_column(String(80),default="")
    amount:Mapped[float]=mapped_column(Float,default=0)
    details_json:Mapped[str]=mapped_column(Text,default="{}")
    status:Mapped[str]=mapped_column(String(30),default="PENDING")
    requested_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    expires_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    decided_by_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    decided_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    decision_note:Mapped[str]=mapped_column(Text,default="")
    consumed_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

def _ensure_schema_upgrades():
    """Apply additive migrations that ``create_all`` cannot add to old tables.

    These migrations never drop or rewrite existing business data. They support
    SQLite/built-in Store Hub and PostgreSQL legacy deployments.
    """
    def ensure_columns(table_name, definitions):
        try:
            existing={str(c.get("name") or "").lower() for c in inspect(engine).get_columns(table_name)}
        except Exception:
            return
        for name, ddl in definitions.items():
            if name.lower() in existing:
                continue
            try:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {name} {ddl}"))
            except Exception as exc:
                _LOG.warning("Schema upgrade failed for %s.%s: %s", table_name, name, exc)

    ensure_columns("employees", {"pin_hash": "VARCHAR(512) DEFAULT ''"})
    ensure_columns("tanks", {
        "tank_type": "VARCHAR(80) DEFAULT 'Display'",
        "capacity_gallons": "FLOAT DEFAULT 0",
        "dimensions": "VARCHAR(120) DEFAULT ''",
        "lighting": "VARCHAR(240) DEFAULT ''",
        "filtration": "VARCHAR(240) DEFAULT ''",
        "notes": "TEXT DEFAULT ''",
        "active": "BOOLEAN DEFAULT TRUE",
    })
    ensure_columns("readings", {
        "orp_mv": "FLOAT",
        "ec_us_cm": "FLOAT",
        "tds_ppm": "FLOAT",
        "dissolved_oxygen_mg_l": "FLOAT",
        "dissolved_oxygen_percent": "FLOAT",
        "flow_rate_gph": "FLOAT",
        "flow_total_gallons": "FLOAT",
        "leak_detected": "BOOLEAN DEFAULT FALSE",
        "salinity_psu": "FLOAT",
        "controller_id": "VARCHAR(120) DEFAULT ''",
        "firmware_version": "VARCHAR(60) DEFAULT ''",
        "rssi_dbm": "FLOAT",
        "supply_voltage": "FLOAT",
        "sensor_faults": "TEXT DEFAULT ''",
        "raw_payload": "TEXT DEFAULT ''",
        "source": "VARCHAR(40) DEFAULT 'HARDWARE'",
        "notes": "TEXT DEFAULT ''",
        "corrected_by_id": "INTEGER",
        "updated_at": "DATETIME",
    })
    ensure_columns("devices", {
        "controller_id": "VARCHAR(120) DEFAULT ''",
        "firmware_version": "VARCHAR(60) DEFAULT ''",
        "ip_address": "VARCHAR(80) DEFAULT ''",
        "mac_address": "VARCHAR(80) DEFAULT ''",
        "rssi_dbm": "FLOAT",
        "supply_voltage": "FLOAT",
        "sensor_capabilities": "TEXT DEFAULT ''",
        "sensor_health_json": "TEXT DEFAULT ''",
        "last_fault": "TEXT DEFAULT ''",
    })
    ensure_columns("time_entries", {
        "clock_in_node_id": "VARCHAR(80) DEFAULT ''",
        "clock_out_node_id": "VARCHAR(80) DEFAULT ''",
        "source": "VARCHAR(40) DEFAULT 'EMPLOYEE'",
    })
    ensure_columns("mobile_device_auth", {
        "login_enabled": "BOOLEAN DEFAULT TRUE",
        "locked": "BOOLEAN DEFAULT FALSE",
        "lock_message": "VARCHAR(500) DEFAULT ''",
        "force_logout_epoch": "FLOAT DEFAULT 0",
        "last_employee_id": "INTEGER",
        "last_employee_name": "VARCHAR(160) DEFAULT ''",
        "last_login_at": "DATETIME",
        "session_expires_at": "DATETIME",
        "pending_command": "VARCHAR(80) DEFAULT ''",
        "pending_command_epoch": "FLOAT DEFAULT 0",
    })
    ensure_columns("store_nodes", {
        "ip_address": "VARCHAR(80) DEFAULT ''",
        "location": "VARCHAR(160) DEFAULT ''",
        "department": "VARCHAR(120) DEFAULT ''",
        "asset_tag": "VARCHAR(80) DEFAULT ''",
        "station": "VARCHAR(120) DEFAULT ''",
        "assigned_to": "VARCHAR(160) DEFAULT ''",
        "notes": "TEXT DEFAULT ''",
        "state": "VARCHAR(40) DEFAULT 'SIGNED OUT'",
        "locked": "BOOLEAN DEFAULT FALSE",
        "locked_by": "VARCHAR(160) DEFAULT ''",
        "locked_since_epoch": "FLOAT DEFAULT 0",
        "signed_in_since_epoch": "FLOAT DEFAULT 0",
        "disabled": "BOOLEAN DEFAULT FALSE",
        "latency_ms": "FLOAT",
        "sort_order": "INTEGER DEFAULT 0",
        "retired": "BOOLEAN DEFAULT FALSE",
        "retired_at": "DATETIME",
        "retired_by": "VARCHAR(160) DEFAULT ''",
    })
    ensure_columns("end_of_day_details", {
        "status": "VARCHAR(40) DEFAULT 'CLOSED'",
        "report_path": "TEXT DEFAULT ''",
        "report_generated_at": "DATETIME",
        "readiness_json": "TEXT DEFAULT ''",
        "hard_blocker_count": "INTEGER DEFAULT 0",
        "warning_count": "INTEGER DEFAULT 0",
        "closed_drawer_count": "INTEGER DEFAULT 0",
        "reconciled_drawer_count": "INTEGER DEFAULT 0",
        "pending_time_requests": "INTEGER DEFAULT 0",
        "unsettled_card_payments": "INTEGER DEFAULT 0",
        "open_breaks": "INTEGER DEFAULT 0",
        "safe_drop_total": "FLOAT DEFAULT 0",
        "safe_cash_expected": "FLOAT DEFAULT 0",
        "safe_cash_counted": "FLOAT DEFAULT 0",
        "safe_cash_variance": "FLOAT DEFAULT 0",
        "deposit_custody_total": "FLOAT DEFAULT 0",
    })
    ensure_columns("end_of_day_drawer_snapshots", {
        "safe_drop_total": "FLOAT DEFAULT 0",
        "drawer_movement_total": "FLOAT DEFAULT 0",
        "safe_cash_loan_total": "FLOAT DEFAULT 0",
        "safe_cash_return_total": "FLOAT DEFAULT 0",
        "cash_refund_total": "FLOAT DEFAULT 0",
    })
    ensure_columns("products", {
        "preferred_supplier_id": "INTEGER",
        "vendor_sku": "VARCHAR(120) DEFAULT ''",
        "stock_location": "VARCHAR(120) DEFAULT ''",
        "bin_location": "VARCHAR(80) DEFAULT ''",
        "safety_stock": "INTEGER DEFAULT 0",
        "max_stock": "INTEGER DEFAULT 0",
        "average_cost": "FLOAT DEFAULT 0",
        "last_cost": "FLOAT DEFAULT 0",
        "last_received_at": "DATETIME",
        "active": "BOOLEAN DEFAULT TRUE",
    })
    ensure_columns("suppliers", {
        "supplier_code": "VARCHAR(80) DEFAULT ''",
        "category": "VARCHAR(100) DEFAULT 'General'",
        "contact_name": "VARCHAR(160) DEFAULT ''",
        "website": "VARCHAR(260) DEFAULT ''",
        "address1": "VARCHAR(220) DEFAULT ''",
        "city": "VARCHAR(120) DEFAULT ''",
        "state": "VARCHAR(80) DEFAULT ''",
        "postal_code": "VARCHAR(30) DEFAULT ''",
        "payment_terms": "VARCHAR(80) DEFAULT 'Net 30'",
        "lead_time_days": "INTEGER DEFAULT 7",
        "minimum_order": "FLOAT DEFAULT 0",
        "free_freight_threshold": "FLOAT DEFAULT 0",
        "rating": "INTEGER DEFAULT 3",
        "preferred": "BOOLEAN DEFAULT FALSE",
        "created_at": "DATETIME",
        "updated_at": "DATETIME",
    })
    ensure_columns("purchase_orders", {
        "supplier_id": "INTEGER",
        "po_number": "VARCHAR(80) DEFAULT ''",
        "subtotal": "FLOAT DEFAULT 0",
        "freight": "FLOAT DEFAULT 0",
        "tax": "FLOAT DEFAULT 0",
        "discount": "FLOAT DEFAULT 0",
        "vendor_reference": "VARCHAR(120) DEFAULT ''",
        "expected_at": "DATETIME",
        "ordered_at": "DATETIME",
        "received_at": "DATETIME",
        "created_by_id": "INTEGER",
        "approved_by_id": "INTEGER",
        "approved_at": "DATETIME",
        "notes": "TEXT DEFAULT ''",
        "updated_at": "DATETIME",
    })
    ensure_columns("purchase_items", {
        "received_quantity": "INTEGER DEFAULT 0",
        "vendor_sku": "VARCHAR(120) DEFAULT ''",
        "notes": "TEXT DEFAULT ''",
    })
    ensure_columns("sales", {
        "return_status": "VARCHAR(30) DEFAULT 'NONE'",
        "loyalty_points_earned": "INTEGER DEFAULT 0",
        "loyalty_points_redeemed": "INTEGER DEFAULT 0",
        "loyalty_discount": "FLOAT DEFAULT 0",
    })
    ensure_columns("retail_settings", {
        "redemption_enabled": "BOOLEAN DEFAULT TRUE",
        "redemption_points_per_dollar": "INTEGER DEFAULT 100",
        "minimum_redemption_points": "INTEGER DEFAULT 100",
        "max_redemption_percent": "FLOAT DEFAULT 100",
    })
    ensure_columns("returns", {
        "return_number": "VARCHAR(80) DEFAULT ''",
        "employee_id": "INTEGER",
        "customer_id": "INTEGER",
        "return_type": "VARCHAR(40) DEFAULT 'RETURN'",
        "refund_method": "VARCHAR(40) DEFAULT 'Original Tender'",
        "original_payment_method": "VARCHAR(40) DEFAULT ''",
        "status": "VARCHAR(30) DEFAULT 'COMPLETED'",
        "manager_id": "INTEGER",
        "exchange_sale_id": "INTEGER",
        "notes": "TEXT DEFAULT ''",
    })
    ensure_columns("cash_safe_drops", {
        "bank_deposit_id": "INTEGER",
        "deposited_at": "DATETIME",
    })
    ensure_columns("livestock", {
        "supplier_id": "INTEGER",
        "supplier_name": "VARCHAR(200) DEFAULT ''",
        "vendor_reference": "VARCHAR(120) DEFAULT ''",
        "acquired_at": "DATETIME",
        "quarantine_start": "DATETIME",
        "quarantine_end": "DATETIME",
        "health_status": "VARCHAR(60) DEFAULT 'GOOD'",
        "acclimation_status": "VARCHAR(60) DEFAULT 'COMPLETE'",
        "size_label": "VARCHAR(80) DEFAULT ''",
        "sex": "VARCHAR(40) DEFAULT 'Unknown'",
        "quantity": "INTEGER DEFAULT 1",
        "notes": "TEXT DEFAULT ''",
        "disposition_reason": "TEXT DEFAULT ''",
        "last_health_check": "DATETIME",
        "updated_at": "DATETIME",
    })

def init_db():
    """Create schema and only the system records required for operation.

    v2.10.9 deliberately does not seed demo employees, products, livestock,
    tanks, devices, readings, alerts, or automation rules. Real operational
    data must come from user setup, inventory import, or actual hardware.
    """
    Base.metadata.create_all(engine)
    _ensure_schema_upgrades()
    with Session() as s:
        if not s.query(Customer).filter_by(name="Walk-In Customer").first():
            s.add(Customer(name="Walk-In Customer"))
        if not s.query(NotificationEndpoint).count():
            s.add(NotificationEndpoint(name="Local Alert Log", endpoint_type="LOCAL", destination="database", enabled=True))
        if not s.query(StoreRevision).filter_by(id=1).first():
            s.add(StoreRevision(id=1, revision=1, updated_at=datetime.now()))
        if not s.query(RetailSetting).filter_by(id=1).first():
            s.add(RetailSetting(id=1))
        s.commit()

# v1.8 retail workflow extensions. These are additive tables, so existing v1.x
# databases remain compatible; init_db/create_all will create only missing tables.
class Supplier(Base):
    __tablename__="suppliers"
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(200),unique=True)
    supplier_code:Mapped[str]=mapped_column(String(80),default="")
    category:Mapped[str]=mapped_column(String(100),default="General")
    contact_name:Mapped[str]=mapped_column(String(160),default="")
    phone:Mapped[str]=mapped_column(String(60),default="")
    email:Mapped[str]=mapped_column(String(200),default="")
    website:Mapped[str]=mapped_column(String(260),default="")
    account_number:Mapped[str]=mapped_column(String(100),default="")
    address1:Mapped[str]=mapped_column(String(220),default="")
    city:Mapped[str]=mapped_column(String(120),default="")
    state:Mapped[str]=mapped_column(String(80),default="")
    postal_code:Mapped[str]=mapped_column(String(30),default="")
    payment_terms:Mapped[str]=mapped_column(String(80),default="Net 30")
    lead_time_days:Mapped[int]=mapped_column(Integer,default=7)
    minimum_order:Mapped[float]=mapped_column(Float,default=0)
    free_freight_threshold:Mapped[float]=mapped_column(Float,default=0)
    rating:Mapped[int]=mapped_column(Integer,default=3)
    preferred:Mapped[bool]=mapped_column(Boolean,default=False)
    notes:Mapped[str]=mapped_column(Text,default="")
    active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class SupplierProduct(Base):
    __tablename__="supplier_products"
    id:Mapped[int]=mapped_column(primary_key=True)
    supplier_id:Mapped[int]=mapped_column(ForeignKey("suppliers.id"))
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"))
    supplier_sku:Mapped[str]=mapped_column(String(120),default="")
    unit_cost:Mapped[float]=mapped_column(Float,default=0)
    case_pack:Mapped[int]=mapped_column(Integer,default=1)
    minimum_quantity:Mapped[int]=mapped_column(Integer,default=1)
    lead_time_days:Mapped[int]=mapped_column(Integer,default=0)
    preferred:Mapped[bool]=mapped_column(Boolean,default=False)
    active:Mapped[bool]=mapped_column(Boolean,default=True)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class PurchaseReceipt(Base):
    __tablename__="purchase_receipts"
    id:Mapped[int]=mapped_column(primary_key=True)
    po_id:Mapped[int]=mapped_column(ForeignKey("purchase_orders.id"))
    receipt_number:Mapped[str]=mapped_column(String(80),default="")
    packing_slip:Mapped[str]=mapped_column(String(120),default="")
    received_by_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    notes:Mapped[str]=mapped_column(Text,default="")
    received_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class PurchaseReceiptItem(Base):
    __tablename__="purchase_receipt_items"
    id:Mapped[int]=mapped_column(primary_key=True)
    receipt_id:Mapped[int]=mapped_column(ForeignKey("purchase_receipts.id"))
    purchase_item_id:Mapped[int]=mapped_column(ForeignKey("purchase_items.id"))
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"))
    quantity_received:Mapped[int]=mapped_column(Integer,default=0)
    quantity_damaged:Mapped[int]=mapped_column(Integer,default=0)
    unit_cost:Mapped[float]=mapped_column(Float,default=0)
    notes:Mapped[str]=mapped_column(Text,default="")

class InventoryCount(Base):
    __tablename__="inventory_counts"
    id:Mapped[int]=mapped_column(primary_key=True)
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"))
    employee_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    expected_quantity:Mapped[int]=mapped_column(Integer,default=0)
    counted_quantity:Mapped[int]=mapped_column(Integer,default=0)
    variance:Mapped[int]=mapped_column(Integer,default=0)
    reason:Mapped[str]=mapped_column(String(160),default="Cycle Count")
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class StockAdjustment(Base):
    __tablename__="stock_adjustments"
    id:Mapped[int]=mapped_column(primary_key=True)
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"))
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    change:Mapped[int]=mapped_column(Integer)
    reason:Mapped[str]=mapped_column(String(200))
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class HeldSale(Base):
    __tablename__="held_sales"
    id:Mapped[int]=mapped_column(primary_key=True)
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    customer_id:Mapped[int|None]=mapped_column(ForeignKey("customers.id"),nullable=True)
    discount_pct:Mapped[float]=mapped_column(Float,default=0)
    note:Mapped[str]=mapped_column(String(250),default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class HeldSaleItem(Base):
    __tablename__="held_sale_items"
    id:Mapped[int]=mapped_column(primary_key=True)
    held_sale_id:Mapped[int]=mapped_column(ForeignKey("held_sales.id"))
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"))
    quantity:Mapped[int]=mapped_column(Integer)

# v1.9 retail operations extensions. Additive tables keep existing v1.x data intact.
class ProductMeta(Base):
    __tablename__="product_meta"
    id:Mapped[int]=mapped_column(primary_key=True)
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"),unique=True)
    supplier_id:Mapped[int|None]=mapped_column(ForeignKey("suppliers.id"),nullable=True)
    brand:Mapped[str]=mapped_column(String(120),default="")
    location:Mapped[str]=mapped_column(String(120),default="")
    target_stock:Mapped[int]=mapped_column(Integer,default=0)
    active:Mapped[bool]=mapped_column(Boolean,default=True)

class CustomerAccount(Base):
    __tablename__="customer_accounts"
    id:Mapped[int]=mapped_column(primary_key=True)
    customer_id:Mapped[int]=mapped_column(ForeignKey("customers.id"),unique=True)
    loyalty_points:Mapped[int]=mapped_column(Integer,default=0)
    store_credit:Mapped[float]=mapped_column(Float,default=0)
    tier:Mapped[str]=mapped_column(String(40),default="Member")
    tax_exempt:Mapped[bool]=mapped_column(Boolean,default=False)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class LoyaltyTransaction(Base):
    __tablename__="loyalty_transactions"
    id:Mapped[int]=mapped_column(primary_key=True)
    customer_id:Mapped[int]=mapped_column(ForeignKey("customers.id"))
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    sale_id:Mapped[int|None]=mapped_column(ForeignKey("sales.id"),nullable=True)
    return_id:Mapped[int|None]=mapped_column(ForeignKey("returns.id"),nullable=True)
    transaction_type:Mapped[str]=mapped_column(String(40),default="ADJUST")
    points_change:Mapped[int]=mapped_column(Integer,default=0)
    balance_after:Mapped[int]=mapped_column(Integer,default=0)
    dollar_value:Mapped[float]=mapped_column(Float,default=0)
    reference:Mapped[str]=mapped_column(String(160),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class RetailSetting(Base):
    """Store-wide retail rules shared by the Hub and every register."""
    __tablename__="retail_settings"
    id:Mapped[int]=mapped_column(primary_key=True,default=1)
    tax_rate:Mapped[float]=mapped_column(Float,default=0.06)
    loyalty_enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    points_per_dollar:Mapped[float]=mapped_column(Float,default=1.0)
    silver_points:Mapped[int]=mapped_column(Integer,default=500)
    gold_points:Mapped[int]=mapped_column(Integer,default=2000)
    platinum_points:Mapped[int]=mapped_column(Integer,default=5000)
    redemption_enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    redemption_points_per_dollar:Mapped[int]=mapped_column(Integer,default=100)
    minimum_redemption_points:Mapped[int]=mapped_column(Integer,default=100)
    max_redemption_percent:Mapped[float]=mapped_column(Float,default=100.0)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class GiftCard(Base):
    __tablename__="gift_cards"
    id:Mapped[int]=mapped_column(primary_key=True)
    code:Mapped[str]=mapped_column(String(80),unique=True)
    balance:Mapped[float]=mapped_column(Float,default=0)
    active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class SpecialOrder(Base):
    __tablename__="special_orders"
    id:Mapped[int]=mapped_column(primary_key=True)
    customer_id:Mapped[int|None]=mapped_column(ForeignKey("customers.id"),nullable=True)
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    status:Mapped[str]=mapped_column(String(40),default="OPEN")
    deposit:Mapped[float]=mapped_column(Float,default=0)
    total:Mapped[float]=mapped_column(Float,default=0)
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    due_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

class SpecialOrderItem(Base):
    __tablename__="special_order_items"
    id:Mapped[int]=mapped_column(primary_key=True)
    order_id:Mapped[int]=mapped_column(ForeignKey("special_orders.id"))
    description:Mapped[str]=mapped_column(String(240))
    quantity:Mapped[int]=mapped_column(Integer,default=1)
    unit_price:Mapped[float]=mapped_column(Float,default=0)

class TimeEntry(Base):
    __tablename__="time_entries"
    id:Mapped[int]=mapped_column(primary_key=True)
    employee_id:Mapped[int]=mapped_column(ForeignKey("employees.id"))
    clock_in:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    clock_out:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    status:Mapped[str]=mapped_column(String(30),default="OPEN")
    notes:Mapped[str]=mapped_column(Text,default="")
    clock_in_node_id:Mapped[str]=mapped_column(String(80),default="")
    clock_out_node_id:Mapped[str]=mapped_column(String(80),default="")
    source:Mapped[str]=mapped_column(String(40),default="EMPLOYEE")

class EmployeeShift(Base):
    __tablename__="employee_shifts"
    id:Mapped[int]=mapped_column(primary_key=True)
    employee_id:Mapped[int]=mapped_column(ForeignKey("employees.id"))
    starts_at:Mapped[datetime]=mapped_column(DateTime)
    ends_at:Mapped[datetime]=mapped_column(DateTime)
    role_label:Mapped[str]=mapped_column(String(100),default="")
    location:Mapped[str]=mapped_column(String(120),default="Store")
    notes:Mapped[str]=mapped_column(Text,default="")
    status:Mapped[str]=mapped_column(String(30),default="SCHEDULED")
    created_by_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class TimeClockRequest(Base):
    __tablename__="time_clock_requests"
    id:Mapped[int]=mapped_column(primary_key=True)
    employee_id:Mapped[int]=mapped_column(ForeignKey("employees.id"))
    time_entry_id:Mapped[int|None]=mapped_column(ForeignKey("time_entries.id"),nullable=True)
    request_type:Mapped[str]=mapped_column(String(50),default="PUNCH_CORRECTION")
    requested_clock_in:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    requested_clock_out:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    reason:Mapped[str]=mapped_column(Text,default="")
    status:Mapped[str]=mapped_column(String(30),default="PENDING")
    manager_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    manager_notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    resolved_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

class EndOfDay(Base):
    __tablename__="end_of_day"
    id:Mapped[int]=mapped_column(primary_key=True)
    business_date:Mapped[str]=mapped_column(String(20))
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    gross_sales:Mapped[float]=mapped_column(Float,default=0)
    refunds:Mapped[float]=mapped_column(Float,default=0)
    cash_sales:Mapped[float]=mapped_column(Float,default=0)
    card_sales:Mapped[float]=mapped_column(Float,default=0)
    expected_cash:Mapped[float]=mapped_column(Float,default=0)
    counted_cash:Mapped[float]=mapped_column(Float,default=0)
    variance:Mapped[float]=mapped_column(Float,default=0)
    notes:Mapped[str]=mapped_column(Text,default="")
    closed_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class EndOfDayPostClaim(Base):
    __tablename__="end_of_day_post_claims"
    business_date:Mapped[str]=mapped_column(String(20),primary_key=True)
    end_of_day_id:Mapped[int|None]=mapped_column(ForeignKey("end_of_day.id"),nullable=True,unique=True)

class EndOfDayDetail(Base):
    __tablename__="end_of_day_details"
    id:Mapped[int]=mapped_column(primary_key=True)
    end_of_day_id:Mapped[int]=mapped_column(ForeignKey("end_of_day.id"),unique=True)
    transaction_count:Mapped[int]=mapped_column(Integer,default=0)
    units_sold:Mapped[int]=mapped_column(Integer,default=0)
    subtotal:Mapped[float]=mapped_column(Float,default=0)
    discounts:Mapped[float]=mapped_column(Float,default=0)
    tax_collected:Mapped[float]=mapped_column(Float,default=0)
    gross_profit_estimate:Mapped[float]=mapped_column(Float,default=0)
    check_sales:Mapped[float]=mapped_column(Float,default=0)
    store_credit_sales:Mapped[float]=mapped_column(Float,default=0)
    gift_card_sales:Mapped[float]=mapped_column(Float,default=0)
    safe_drop_total:Mapped[float]=mapped_column(Float,default=0)
    safe_cash_expected:Mapped[float]=mapped_column(Float,default=0)
    safe_cash_counted:Mapped[float]=mapped_column(Float,default=0)
    safe_cash_variance:Mapped[float]=mapped_column(Float,default=0)
    deposit_custody_total:Mapped[float]=mapped_column(Float,default=0)
    tender_variance:Mapped[float]=mapped_column(Float,default=0)
    drawer_variance:Mapped[float]=mapped_column(Float,default=0)
    open_orders:Mapped[int]=mapped_column(Integer,default=0)
    open_work_orders:Mapped[int]=mapped_column(Integer,default=0)
    critical_alerts:Mapped[int]=mapped_column(Integer,default=0)
    clocked_in_employees:Mapped[int]=mapped_column(Integer,default=0)
    report_notes:Mapped[str]=mapped_column(Text,default="")
    # v2.11.1 immutable close-readiness/report linkage metadata.
    status:Mapped[str]=mapped_column(String(40),default="CLOSED")
    report_path:Mapped[str]=mapped_column(Text,default="")
    report_generated_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    readiness_json:Mapped[str]=mapped_column(Text,default="")
    hard_blocker_count:Mapped[int]=mapped_column(Integer,default=0)
    warning_count:Mapped[int]=mapped_column(Integer,default=0)
    closed_drawer_count:Mapped[int]=mapped_column(Integer,default=0)
    reconciled_drawer_count:Mapped[int]=mapped_column(Integer,default=0)
    pending_time_requests:Mapped[int]=mapped_column(Integer,default=0)
    unsettled_card_payments:Mapped[int]=mapped_column(Integer,default=0)
    open_breaks:Mapped[int]=mapped_column(Integer,default=0)

class EndOfDayDrawerSnapshot(Base):
    """Immutable drawer reconciliation captured with a posted business-day close."""
    __tablename__="end_of_day_drawer_snapshots"
    id:Mapped[int]=mapped_column(primary_key=True)
    end_of_day_id:Mapped[int]=mapped_column(ForeignKey("end_of_day.id"))
    cash_session_id:Mapped[int]=mapped_column(ForeignKey("cash_sessions.id"))
    node_id:Mapped[str]=mapped_column(String(80),default="")
    node_name:Mapped[str]=mapped_column(String(160),default="")
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    opened_at:Mapped[datetime]=mapped_column(DateTime)
    closed_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    opening:Mapped[float]=mapped_column(Float,default=0)
    expected:Mapped[float]=mapped_column(Float,default=0)
    counted:Mapped[float]=mapped_column(Float,default=0)
    variance:Mapped[float]=mapped_column(Float,default=0)
    tender_variance:Mapped[float]=mapped_column(Float,default=0)
    safe_drop_total:Mapped[float]=mapped_column(Float,default=0)
    drawer_movement_total:Mapped[float]=mapped_column(Float,default=0)
    safe_cash_loan_total:Mapped[float]=mapped_column(Float,default=0)
    safe_cash_return_total:Mapped[float]=mapped_column(Float,default=0)
    cash_refund_total:Mapped[float]=mapped_column(Float,default=0)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

# v2.3 merchandising + CRM extensions. Additive only: existing databases are preserved.
class ProductProfile(Base):
    __tablename__="product_profiles"
    id:Mapped[int]=mapped_column(primary_key=True)
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"),unique=True)
    brand:Mapped[str]=mapped_column(String(140),default="")
    vendor_sku:Mapped[str]=mapped_column(String(100),default="")
    department:Mapped[str]=mapped_column(String(100),default="")
    subcategory:Mapped[str]=mapped_column(String(100),default="")
    description:Mapped[str]=mapped_column(Text,default="")
    image_path:Mapped[str]=mapped_column(String(500),default="")
    location:Mapped[str]=mapped_column(String(120),default="")
    size_variant:Mapped[str]=mapped_column(String(120),default="")
    tags:Mapped[str]=mapped_column(String(400),default="")
    target_stock:Mapped[int]=mapped_column(Integer,default=0)
    max_stock:Mapped[int]=mapped_column(Integer,default=0)
    warranty_days:Mapped[int]=mapped_column(Integer,default=0)
    active:Mapped[bool]=mapped_column(Boolean,default=True)
    featured:Mapped[bool]=mapped_column(Boolean,default=False)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class CustomerProfile(Base):
    __tablename__="customer_profiles"
    id:Mapped[int]=mapped_column(primary_key=True)
    customer_id:Mapped[int]=mapped_column(ForeignKey("customers.id"),unique=True)
    company:Mapped[str]=mapped_column(String(180),default="")
    customer_type:Mapped[str]=mapped_column(String(80),default="Retail")
    address1:Mapped[str]=mapped_column(String(220),default="")
    address2:Mapped[str]=mapped_column(String(220),default="")
    city:Mapped[str]=mapped_column(String(120),default="")
    state:Mapped[str]=mapped_column(String(80),default="")
    postal_code:Mapped[str]=mapped_column(String(30),default="")
    preferred_contact:Mapped[str]=mapped_column(String(40),default="Email")
    tags:Mapped[str]=mapped_column(String(400),default="")
    source:Mapped[str]=mapped_column(String(100),default="")
    discount_pct:Mapped[float]=mapped_column(Float,default=0)
    credit_limit:Mapped[float]=mapped_column(Float,default=0)
    marketing_opt_in:Mapped[bool]=mapped_column(Boolean,default=False)
    do_not_contact:Mapped[bool]=mapped_column(Boolean,default=False)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class CustomerAquarium(Base):
    __tablename__="customer_aquariums"
    id:Mapped[int]=mapped_column(primary_key=True)
    customer_id:Mapped[int]=mapped_column(ForeignKey("customers.id"))
    name:Mapped[str]=mapped_column(String(160),default="Home Aquarium")
    aquarium_type:Mapped[str]=mapped_column(String(80),default="Reef")
    gallons:Mapped[float]=mapped_column(Float,default=0)
    dimensions:Mapped[str]=mapped_column(String(100),default="")
    lighting:Mapped[str]=mapped_column(String(180),default="")
    filtration:Mapped[str]=mapped_column(String(180),default="")
    livestock_notes:Mapped[str]=mapped_column(Text,default="")
    target_salinity:Mapped[float]=mapped_column(Float,default=1.025)
    notes:Mapped[str]=mapped_column(Text,default="")
    active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class CustomerInteraction(Base):
    __tablename__="customer_interactions"
    id:Mapped[int]=mapped_column(primary_key=True)
    customer_id:Mapped[int]=mapped_column(ForeignKey("customers.id"))
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    interaction_type:Mapped[str]=mapped_column(String(80),default="Note")
    subject:Mapped[str]=mapped_column(String(220),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)


# v2.5 store operations extensions. Additive tables preserve all existing data.
class CashTenderAudit(Base):
    __tablename__="cash_tender_audits"
    id:Mapped[int]=mapped_column(primary_key=True)
    sale_id:Mapped[int]=mapped_column(ForeignKey("sales.id"),unique=True)
    cash_session_id:Mapped[int|None]=mapped_column(ForeignKey("cash_sessions.id"),nullable=True)
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    amount_due:Mapped[float]=mapped_column(Float,default=0)
    tendered:Mapped[float]=mapped_column(Float,default=0)
    expected_change:Mapped[float]=mapped_column(Float,default=0)
    actual_change:Mapped[float]=mapped_column(Float,default=0)
    net_cash:Mapped[float]=mapped_column(Float,default=0)
    variance:Mapped[float]=mapped_column(Float,default=0)
    note:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class CashSafeDrop(Base):
    """Cash removed from an open drawer and secured in the store safe.

    Safe drops reduce expected physical drawer cash but never reduce revenue.
    Rows are retained for End-of-Day and audit history; corrections are voids,
    not destructive deletes.
    """
    __tablename__="cash_safe_drops"
    id:Mapped[int]=mapped_column(primary_key=True)
    cash_session_id:Mapped[int]=mapped_column(ForeignKey("cash_sessions.id"))
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    amount:Mapped[float]=mapped_column(Float,default=0)
    bag_id:Mapped[str]=mapped_column(String(120),default="")
    reason:Mapped[str]=mapped_column(String(200),default="Excess drawer cash")
    witness:Mapped[str]=mapped_column(String(160),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    status:Mapped[str]=mapped_column(String(30),default="POSTED")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    voided_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    voided_by_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    void_reason:Mapped[str]=mapped_column(Text,default="")
    bank_deposit_id:Mapped[int|None]=mapped_column(ForeignKey("bank_deposits.id"),nullable=True)
    deposited_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

class CashDrawerMovement(Base):
    """Non-sale cash movement affecting one drawer's physical expected cash."""
    __tablename__="cash_drawer_movements"
    id:Mapped[int]=mapped_column(primary_key=True)
    cash_session_id:Mapped[int]=mapped_column(ForeignKey("cash_sessions.id"))
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    movement_type:Mapped[str]=mapped_column(String(50),default="ADJUSTMENT")
    amount:Mapped[float]=mapped_column(Float,default=0)  # signed: + into drawer, - out of drawer
    reference_type:Mapped[str]=mapped_column(String(50),default="")
    reference_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    reason:Mapped[str]=mapped_column(String(200),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    status:Mapped[str]=mapped_column(String(30),default="POSTED")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    voided_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    voided_by_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    void_reason:Mapped[str]=mapped_column(Text,default="")

class SafeCashGuard(Base):
    __tablename__="safe_cash_guard"
    id:Mapped[int]=mapped_column(primary_key=True)

class SafeCashTransaction(Base):
    """Operating change-fund ledger, completely separate from deposit drops."""
    __tablename__="safe_cash_transactions"
    id:Mapped[int]=mapped_column(primary_key=True)
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    cash_session_id:Mapped[int|None]=mapped_column(ForeignKey("cash_sessions.id"),nullable=True)
    transaction_type:Mapped[str]=mapped_column(String(50),default="ADJUSTMENT")
    amount:Mapped[float]=mapped_column(Float,default=0)  # signed: + into safe cash, - out of safe cash
    reference:Mapped[str]=mapped_column(String(160),default="")
    witness:Mapped[str]=mapped_column(String(160),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    status:Mapped[str]=mapped_column(String(30),default="POSTED")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    voided_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    voided_by_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    void_reason:Mapped[str]=mapped_column(Text,default="")

class SafeCashCount(Base):
    __tablename__="safe_cash_counts"
    id:Mapped[int]=mapped_column(primary_key=True)
    business_date:Mapped[str]=mapped_column(String(20))
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    expected:Mapped[float]=mapped_column(Float,default=0)
    counted:Mapped[float]=mapped_column(Float,default=0)
    variance:Mapped[float]=mapped_column(Float,default=0)
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class BankDeposit(Base):
    __tablename__="bank_deposits"
    id:Mapped[int]=mapped_column(primary_key=True)
    deposit_number:Mapped[str]=mapped_column(String(80),unique=True)
    employee_id:Mapped[int|None]=mapped_column(ForeignKey("employees.id"),nullable=True)
    amount:Mapped[float]=mapped_column(Float,default=0)
    bag_id:Mapped[str]=mapped_column(String(120),default="")
    bank_reference:Mapped[str]=mapped_column(String(160),default="")
    status:Mapped[str]=mapped_column(String(30),default="PREPARED")
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    deposited_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

class BreakEntry(Base):
    __tablename__="break_entries"
    id:Mapped[int]=mapped_column(primary_key=True)
    time_entry_id:Mapped[int]=mapped_column(ForeignKey("time_entries.id"))
    employee_id:Mapped[int]=mapped_column(ForeignKey("employees.id"))
    break_type:Mapped[str]=mapped_column(String(40),default="Break")
    started_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    ended_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    notes:Mapped[str]=mapped_column(Text,default="")


# v2.6 store-network extensions. All terminals use the same central database in network mode.
class StoreRevision(Base):
    __tablename__="store_revision"
    id:Mapped[int]=mapped_column(primary_key=True,default=1)
    revision:Mapped[int]=mapped_column(Integer,default=0)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class StoreNode(Base):
    __tablename__="store_nodes"
    id:Mapped[int]=mapped_column(primary_key=True)
    node_id:Mapped[str]=mapped_column(String(80),unique=True)
    node_name:Mapped[str]=mapped_column(String(160),default="POS Terminal")
    node_role:Mapped[str]=mapped_column(String(80),default="Register")
    computer_name:Mapped[str]=mapped_column(String(160),default="")
    ip_address:Mapped[str]=mapped_column(String(80),default="")
    location:Mapped[str]=mapped_column(String(160),default="")
    department:Mapped[str]=mapped_column(String(120),default="")
    asset_tag:Mapped[str]=mapped_column(String(80),default="")
    station:Mapped[str]=mapped_column(String(120),default="")
    assigned_to:Mapped[str]=mapped_column(String(160),default="")
    notes:Mapped[str]=mapped_column(Text,default="")
    app_version:Mapped[str]=mapped_column(String(30),default="")
    last_user:Mapped[str]=mapped_column(String(160),default="")
    state:Mapped[str]=mapped_column(String(40),default="SIGNED OUT")
    locked:Mapped[bool]=mapped_column(Boolean,default=False)
    locked_by:Mapped[str]=mapped_column(String(160),default="")
    locked_since_epoch:Mapped[float]=mapped_column(Float,default=0)
    signed_in_since_epoch:Mapped[float]=mapped_column(Float,default=0)
    disabled:Mapped[bool]=mapped_column(Boolean,default=False)
    latency_ms:Mapped[float|None]=mapped_column(Float,nullable=True)
    sort_order:Mapped[int]=mapped_column(Integer,default=0)
    retired:Mapped[bool]=mapped_column(Boolean,default=False)
    retired_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    retired_by:Mapped[str]=mapped_column(String(160),default="")
    last_seen:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    active:Mapped[bool]=mapped_column(Boolean,default=True)

class MobileDeviceAuth(Base):
    """Paired Android/PWA terminal credential. Only a SHA-256 token hash is stored."""
    __tablename__="mobile_device_auth"
    id:Mapped[int]=mapped_column(primary_key=True)
    node_id:Mapped[str]=mapped_column(String(80),unique=True)
    token_hash:Mapped[str]=mapped_column(String(128),unique=True)
    device_name:Mapped[str]=mapped_column(String(160),default="DPN Aqua Labs Mobile")
    device_model:Mapped[str]=mapped_column(String(160),default="")
    platform:Mapped[str]=mapped_column(String(80),default="Android")
    app_version:Mapped[str]=mapped_column(String(40),default="")
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    login_enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    locked:Mapped[bool]=mapped_column(Boolean,default=False)
    lock_message:Mapped[str]=mapped_column(String(500),default="")
    force_logout_epoch:Mapped[float]=mapped_column(Float,default=0)
    last_employee_id:Mapped[int|None]=mapped_column(Integer,nullable=True)
    last_employee_name:Mapped[str]=mapped_column(String(160),default="")
    last_login_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    session_expires_at:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    pending_command:Mapped[str]=mapped_column(String(80),default="")
    pending_command_epoch:Mapped[float]=mapped_column(Float,default=0)
    paired_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    last_seen:Mapped[datetime|None]=mapped_column(DateTime,nullable=True)

class ProductAsset(Base):
    __tablename__="product_assets"
    id:Mapped[int]=mapped_column(primary_key=True)
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"),unique=True)
    filename:Mapped[str]=mapped_column(String(255),default="")
    mime_type:Mapped[str]=mapped_column(String(80),default="image/jpeg")
    image_data:Mapped[bytes|None]=mapped_column(LargeBinary,nullable=True)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)



# v2.9 website / omnichannel commerce extensions. Shared by POS and self-hosted website.
class WebsiteOrder(Base):
    __tablename__="website_orders"
    id:Mapped[int]=mapped_column(primary_key=True)
    order_number:Mapped[str]=mapped_column(String(80),unique=True)
    customer_id:Mapped[int|None]=mapped_column(ForeignKey("customers.id"),nullable=True)
    sale_id:Mapped[int|None]=mapped_column(ForeignKey("sales.id"),nullable=True)
    status:Mapped[str]=mapped_column(String(40),default="NEW")
    payment_status:Mapped[str]=mapped_column(String(40),default="PENDING")
    fulfillment_method:Mapped[str]=mapped_column(String(40),default="STORE_PICKUP")
    customer_name:Mapped[str]=mapped_column(String(200),default="")
    email:Mapped[str]=mapped_column(String(200),default="")
    phone:Mapped[str]=mapped_column(String(80),default="")
    address1:Mapped[str]=mapped_column(String(220),default="")
    city:Mapped[str]=mapped_column(String(120),default="")
    state:Mapped[str]=mapped_column(String(80),default="")
    postal_code:Mapped[str]=mapped_column(String(30),default="")
    subtotal:Mapped[float]=mapped_column(Float,default=0)
    tax:Mapped[float]=mapped_column(Float,default=0)
    total:Mapped[float]=mapped_column(Float,default=0)
    notes:Mapped[str]=mapped_column(Text,default="")
    source:Mapped[str]=mapped_column(String(40),default="WEBSITE")
    created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

class WebsiteOrderSubmission(Base):
    __tablename__="website_order_submissions"
    idempotency_key:Mapped[str]=mapped_column(String(36),primary_key=True)
    request_fingerprint:Mapped[str]=mapped_column(String(64))
    order_id:Mapped[int|None]=mapped_column(ForeignKey("website_orders.id"),nullable=True,unique=True)

class WebsiteOrderItem(Base):
    __tablename__="website_order_items"
    id:Mapped[int]=mapped_column(primary_key=True)
    order_id:Mapped[int]=mapped_column(ForeignKey("website_orders.id"))
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"))
    product_name:Mapped[str]=mapped_column(String(220),default="")
    sku:Mapped[str]=mapped_column(String(100),default="")
    quantity:Mapped[int]=mapped_column(Integer,default=1)
    unit_price:Mapped[float]=mapped_column(Float,default=0)
    line_total:Mapped[float]=mapped_column(Float,default=0)

class WebsiteSetting(Base):
    __tablename__="website_settings"
    id:Mapped[int]=mapped_column(primary_key=True,default=1)
    store_name:Mapped[str]=mapped_column(String(180),default="DPN Aqua Labs")
    tagline:Mapped[str]=mapped_column(String(240),default="Aquariums. Livestock. Systems.")
    phone:Mapped[str]=mapped_column(String(80),default="")
    email:Mapped[str]=mapped_column(String(200),default="")
    address:Mapped[str]=mapped_column(String(300),default="")
    pickup_enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    shipping_enabled:Mapped[bool]=mapped_column(Boolean,default=False)
    online_orders_enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    tax_rate:Mapped[float]=mapped_column(Float,default=0.0)
    updated_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.now)

@event.listens_for(Session,"before_commit")
def _bump_store_revision(session):
    if session.info.get("skip_revision"): return
    try:
        with session.no_autoflush:
            row=session.get(StoreRevision,1)
            if row:
                row.revision=(row.revision or 0)+1; row.updated_at=datetime.now()
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

class CashSessionTerminal(Base):
    __tablename__='cash_session_terminals'
    id:Mapped[int]=mapped_column(primary_key=True)
    cash_session_id:Mapped[int]=mapped_column(ForeignKey('cash_sessions.id'),unique=True)
    node_id:Mapped[str]=mapped_column(String(80),default='')
    node_name:Mapped[str]=mapped_column(String(160),default='')

class CashTerminalGuard(Base):
    __tablename__='cash_terminal_guards'
    node_id:Mapped[str]=mapped_column(String(80),primary_key=True)
