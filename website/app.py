from __future__ import annotations
import os, sys, hmac, secrets, logging
from datetime import datetime, date
from pathlib import Path
from urllib.parse import quote_plus

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))

from fastapi import FastAPI, Request, HTTPException, Form
from fastapi.responses import HTMLResponse, RedirectResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
from app.db import Base, Product, ProductProfile, ProductAsset, Customer, CustomerProfile, Sale, SaleItem, WebsiteOrder, WebsiteOrderItem, WebsiteSetting, StoreRevision, engine as POS_ENGINE

HERE=Path(__file__).resolve().parent

_LOG = logging.getLogger(__name__)

def load_env():
    p=HERE/'.env'
    if not p.exists():return
    for raw in p.read_text(encoding='utf-8').splitlines():
        raw=raw.strip()
        if not raw or raw.startswith('#') or '=' not in raw:continue
        k,v=raw.split('=',1);os.environ.setdefault(k.strip(),v.strip().strip('"'))
load_env()

def env(name,default=''):return os.environ.get(name,default)

def database_url():
    url=env('DPN_DATABASE_URL')
    if url:return url
    host=env('DPN_DB_HOST','127.0.0.1');port=int(env('DPN_DB_PORT','5432'));db=env('DPN_DB_NAME','dpn_aqua_labs');user=env('DPN_DB_USER','dpn_aqua');pw=env('DPN_DB_PASSWORD','');ssl=env('DPN_DB_SSLMODE','prefer')
    return f"postgresql+psycopg://{quote_plus(user)}:{quote_plus(pw)}@{host}:{port}/{quote_plus(db)}?sslmode={ssl}"

_DB_URL=env('DPN_DATABASE_URL','').strip()
if _DB_URL:
    _ENGINE_KW={'future':True,'pool_pre_ping':True}
    if _DB_URL.startswith('postgresql'): _ENGINE_KW['connect_args']={'connect_timeout':5}
    ENGINE=create_engine(_DB_URL,**_ENGINE_KW)
else:
    # Default to the same configured data engine as the POS. This supports both
    # PostgreSQL and the self-contained built-in DPN Store Hub without a second
    # website-only database configuration.
    ENGINE=POS_ENGINE
WebSession=sessionmaker(bind=ENGINE,expire_on_commit=False)
Base.metadata.create_all(ENGINE)

app=FastAPI(title='DPN Aqua Labs Web Store',version='2.11.6',docs_url=None,redoc_url=None)
app.add_middleware(SessionMiddleware,secret_key=env('DPN_WEB_SECRET') or secrets.token_urlsafe(48),same_site='lax',https_only=env('DPN_COOKIE_HTTPS','0')=='1')
app.mount('/static',StaticFiles(directory=HERE/'static'),name='static')
templates=Jinja2Templates(directory=str(HERE/'templates'))

ADMIN_PASSWORD=env('DPN_WEB_ADMIN_PASSWORD','')

def get_settings(s):
    x=s.get(WebsiteSetting,1)
    if not x:
        x=WebsiteSetting(id=1,store_name='DPN Aqua Labs');s.add(x);s.commit()
    return x

def bump(s):
    r=s.get(StoreRevision,1)
    if not r:r=StoreRevision(id=1,revision=1,updated_at=datetime.now());s.add(r)
    else:r.revision=(r.revision or 0)+1;r.updated_at=datetime.now()

def product_dict(s,p):
    prof=s.query(ProductProfile).filter_by(product_id=p.id).first()
    asset=s.query(ProductAsset).filter_by(product_id=p.id).first()
    return {'id':p.id,'sku':p.sku,'barcode':p.barcode,'name':p.name,'category':p.category,'price':round(p.price or 0,2),'quantity':p.quantity or 0,'reorder_point':p.reorder_point or 0,'brand':getattr(prof,'brand','') if prof else '', 'department':getattr(prof,'department','') if prof else '', 'description':getattr(prof,'description','') if prof else '', 'featured':bool(getattr(prof,'featured',False)) if prof else False,'active':bool(getattr(prof,'active',True)) if prof else True,'has_image':bool(asset and asset.image_data)}

def base_context(request,s,**extra):
    st=get_settings(s)
    ctx={'request':request,'settings':st,'store_revision':(s.get(StoreRevision,1).revision if s.get(StoreRevision,1) else 0),'year':datetime.now().year}
    ctx.update(extra);return ctx

def admin_ok(request):return bool(request.session.get('admin'))
def require_admin(request):
    if not admin_ok(request):raise HTTPException(401,'Admin sign-in required')

@app.get('/health')
def health():
    try:
        with ENGINE.connect() as c:c.exec_driver_sql('SELECT 1')
        return {'ok':True,'service':'DPN Aqua Labs Web Store','version':'2.11.6'}
    except Exception as exc:
        _LOG.warning('Website database health check failed', exc_info=exc)
        return JSONResponse({'ok':False,'error':'Service unavailable'},status_code=503)

@app.get('/',response_class=HTMLResponse)
def home(request:Request):
    with WebSession() as s:
        products=s.query(Product).order_by(Product.id.desc()).all();pd=[product_dict(s,p) for p in products];featured=[x for x in pd if x['active'] and x['quantity']>0 and x['featured']][:8]
        if not featured:featured=[x for x in pd if x['active'] and x['quantity']>0][:8]
        # Popular products from POS sales and completed website sales.
        popular=[]
        try:
            agg=s.query(SaleItem.product_id,func.sum(SaleItem.quantity).label('units')).group_by(SaleItem.product_id).order_by(func.sum(SaleItem.quantity).desc()).limit(6).all()
            for pid,units in agg:
                p=s.get(Product,pid)
                if p: d=product_dict(s,p);d['units_sold']=int(units or 0);popular.append(d)
        except Exception as exc:
            _LOG.debug("Popular-product aggregation unavailable", exc_info=exc)
        return templates.TemplateResponse('home.html',base_context(request,s,featured=featured,popular=popular))

@app.get('/shop',response_class=HTMLResponse)
def shop(request:Request,q:str='',category:str=''):
    with WebSession() as s:
        rows=s.query(Product).order_by(Product.name).all();products=[product_dict(s,p) for p in rows];products=[x for x in products if x['active']]
        if q:
            nq=q.lower();products=[x for x in products if nq in x['name'].lower() or nq in x['sku'].lower() or nq in x['brand'].lower() or nq in x['category'].lower()]
        if category:products=[x for x in products if x['category']==category]
        cats=sorted({p.category for p in rows if p.category})
        return templates.TemplateResponse('shop.html',base_context(request,s,products=products,categories=cats,q=q,category=category))

@app.get('/product/{product_id}',response_class=HTMLResponse)
def product_page(request:Request,product_id:int):
    with WebSession() as s:
        p=s.get(Product,product_id)
        if not p:raise HTTPException(404)
        return templates.TemplateResponse('product.html',base_context(request,s,product=product_dict(s,p)))

@app.get('/media/product/{product_id}')
def product_image(product_id:int):
    with WebSession() as s:
        a=s.query(ProductAsset).filter_by(product_id=product_id).first()
        if not a or not a.image_data:return RedirectResponse('/static/product-placeholder.svg')
        return Response(bytes(a.image_data),media_type=a.mime_type or 'image/jpeg',headers={'Cache-Control':'public,max-age=300'})

@app.get('/cart',response_class=HTMLResponse)
def cart(request:Request):
    with WebSession() as s:return templates.TemplateResponse('cart.html',base_context(request,s))

@app.get('/checkout',response_class=HTMLResponse)
def checkout(request:Request):
    with WebSession() as s:return templates.TemplateResponse('checkout.html',base_context(request,s))

@app.get('/order/{order_number}',response_class=HTMLResponse)
def order_status(request:Request,order_number:str):
    with WebSession() as s:
        o=s.query(WebsiteOrder).filter_by(order_number=order_number).first()
        if not o:raise HTTPException(404)
        items=s.query(WebsiteOrderItem).filter_by(order_id=o.id).all()
        return templates.TemplateResponse('order.html',base_context(request,s,order=o,items=items))

@app.get('/api/catalog')
def api_catalog():
    with WebSession() as s:return {'revision':(s.get(StoreRevision,1).revision if s.get(StoreRevision,1) else 0),'products':[product_dict(s,p) for p in s.query(Product).order_by(Product.name).all() if product_dict(s,p)['active']]}

@app.get('/api/status')
def api_status():
    with WebSession() as s:
        r=s.get(StoreRevision,1);return {'revision':r.revision if r else 0,'updated_at':r.updated_at.isoformat() if r else None}

@app.post('/api/orders')
async def create_order(request:Request):
    data=await request.json();items=data.get('items') or [];info=data.get('customer') or {};fulfillment=(data.get('fulfillment') or 'STORE_PICKUP').upper();notes=str(data.get('notes') or '')[:1200]
    if not items:raise HTTPException(400,'Cart is empty')
    name=str(info.get('name') or '').strip();email=str(info.get('email') or '').strip();phone=str(info.get('phone') or '').strip()
    if not name or not (email or phone):raise HTTPException(400,'Name and email or phone are required')
    with WebSession() as s:
        st=get_settings(s)
        if not st.online_orders_enabled:raise HTTPException(409,'Online ordering is temporarily unavailable')
        # Lock product rows, validate current stock and reserve it atomically.
        wanted={int(x['product_id']):max(1,int(x.get('quantity',1))) for x in items}
        products={}
        for pid,qty in wanted.items():
            p=s.query(Product).filter(Product.id==pid).with_for_update().first()
            if not p:raise HTTPException(404,f'Product {pid} not found')
            prof=s.query(ProductProfile).filter_by(product_id=pid).first()
            if prof and not prof.active:raise HTTPException(409,f'{p.name} is no longer available')
            if (p.quantity or 0)<qty:raise HTTPException(409,f'Only {p.quantity or 0} of {p.name} remain in stock')
            products[pid]=p
        cust=None
        if email:cust=s.query(Customer).filter(func.lower(Customer.email)==email.lower()).first()
        if not cust and phone:cust=s.query(Customer).filter(Customer.phone==phone).first()
        if not cust:
            cust=Customer(name=name,email=email,phone=phone,notes='Created by DPN Aqua Labs website');s.add(cust);s.flush()
        else:
            cust.name=name or cust.name;cust.email=email or cust.email;cust.phone=phone or cust.phone
        prof=s.query(CustomerProfile).filter_by(customer_id=cust.id).first()
        if not prof:prof=CustomerProfile(customer_id=cust.id);s.add(prof)
        prof.address1=str(info.get('address1') or prof.address1 or '')[:220];prof.city=str(info.get('city') or prof.city or '')[:120];prof.state=str(info.get('state') or prof.state or '')[:80];prof.postal_code=str(info.get('postal_code') or prof.postal_code or '')[:30];prof.source='Website';prof.updated_at=datetime.now()
        subtotal=sum((products[pid].price or 0)*qty for pid,qty in wanted.items());tax=round(subtotal*(st.tax_rate or 0)/100.0,2);total=round(subtotal+tax,2);number='WEB-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(2).upper()
        order=WebsiteOrder(order_number=number,customer_id=cust.id,status='NEW',payment_status='PENDING',fulfillment_method=fulfillment,customer_name=name,email=email,phone=phone,address1=str(info.get('address1') or ''),city=str(info.get('city') or ''),state=str(info.get('state') or ''),postal_code=str(info.get('postal_code') or ''),subtotal=subtotal,tax=tax,total=total,notes=notes,created_at=datetime.now(),updated_at=datetime.now());s.add(order);s.flush()
        for pid,qty in wanted.items():
            p=products[pid];p.quantity=(p.quantity or 0)-qty;s.add(WebsiteOrderItem(order_id=order.id,product_id=p.id,product_name=p.name,sku=p.sku,quantity=qty,unit_price=p.price or 0,line_total=(p.price or 0)*qty))
        bump(s);s.commit()
        return {'ok':True,'order_number':number,'total':total,'status':'NEW','redirect':f'/order/{number}'}

@app.get('/admin/login',response_class=HTMLResponse)
def admin_login(request:Request):
    with WebSession() as s:return templates.TemplateResponse('admin_login.html',base_context(request,s,error=''))

@app.post('/admin/login',response_class=HTMLResponse)
def admin_login_post(request:Request,password:str=Form(...)):
    if not ADMIN_PASSWORD or not hmac.compare_digest(password,ADMIN_PASSWORD):
        with WebSession() as s:return templates.TemplateResponse('admin_login.html',base_context(request,s,error='Invalid administrator password.'),status_code=401)
    request.session['admin']=True;return RedirectResponse('/admin',303)

@app.get('/admin/logout')
def admin_logout(request:Request):request.session.clear();return RedirectResponse('/',303)

@app.get('/admin',response_class=HTMLResponse)
def admin_dashboard(request:Request):
    if not admin_ok(request):return RedirectResponse('/admin/login',303)
    with WebSession() as s:
        today=date.today();orders=s.query(WebsiteOrder).order_by(WebsiteOrder.id.desc()).limit(12).all();products=s.query(Product).all();sales=s.query(Sale).filter(func.date(Sale.created_at)==today.isoformat()).all()
        metrics={'website_new':s.query(WebsiteOrder).filter_by(status='NEW').count(),'low_stock':sum((p.quantity or 0)<=p.reorder_point for p in products),'inventory_value':sum((p.quantity or 0)*(p.price or 0) for p in products),'today_sales':sum(x.total or 0 for x in sales),'today_tx':len(sales)}
        return templates.TemplateResponse('admin_dashboard.html',base_context(request,s,orders=orders,metrics=metrics))

@app.get('/admin/inventory',response_class=HTMLResponse)
def admin_inventory(request:Request):
    if not admin_ok(request):return RedirectResponse('/admin/login',303)
    with WebSession() as s:
        products=[product_dict(s,p) for p in s.query(Product).order_by(Product.name).all()]
        return templates.TemplateResponse('admin_inventory.html',base_context(request,s,products=products))

@app.post('/admin/inventory/{product_id}')
def admin_inventory_update(request:Request,product_id:int,quantity:int=Form(...),price:float=Form(...),featured:bool=Form(False)):
    require_admin(request)
    with WebSession() as s:
        p=s.query(Product).filter(Product.id==product_id).with_for_update().first()
        if not p:raise HTTPException(404)
        p.quantity=max(0,int(quantity));p.price=max(0,float(price));prof=s.query(ProductProfile).filter_by(product_id=p.id).first()
        if not prof:prof=ProductProfile(product_id=p.id);s.add(prof)
        prof.featured=featured;prof.updated_at=datetime.now();bump(s);s.commit()
    return RedirectResponse('/admin/inventory',303)

@app.get('/admin/orders',response_class=HTMLResponse)
def admin_orders(request:Request):
    if not admin_ok(request):return RedirectResponse('/admin/login',303)
    with WebSession() as s:
        orders=s.query(WebsiteOrder).order_by(WebsiteOrder.id.desc()).limit(500).all()
        return templates.TemplateResponse('admin_orders.html',base_context(request,s,orders=orders))

@app.get('/admin/settings',response_class=HTMLResponse)
def admin_settings(request:Request):
    if not admin_ok(request):return RedirectResponse('/admin/login',303)
    with WebSession() as s:return templates.TemplateResponse('admin_settings.html',base_context(request,s))

@app.post('/admin/settings')
def admin_settings_save(request:Request,store_name:str=Form(...),tagline:str=Form(''),phone:str=Form(''),email:str=Form(''),address:str=Form(''),tax_rate:float=Form(0),online_orders_enabled:bool=Form(False),pickup_enabled:bool=Form(False),shipping_enabled:bool=Form(False)):
    require_admin(request)
    with WebSession() as s:
        st=get_settings(s);st.store_name=store_name;st.tagline=tagline;st.phone=phone;st.email=email;st.address=address;st.tax_rate=max(0,float(tax_rate));st.online_orders_enabled=online_orders_enabled;st.pickup_enabled=pickup_enabled;st.shipping_enabled=shipping_enabled;st.updated_at=datetime.now();bump(s);s.commit()
    return RedirectResponse('/admin/settings',303)
