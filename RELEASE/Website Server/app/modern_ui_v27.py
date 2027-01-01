"""DPN Aqua Labs Store Mesh discovery and pairing layer.

Provides LAN discovery, temporary pairing codes, encrypted credential transfer,
guided join workflows, sync health, and connection diagnostics for the built-in
Store Hub while retaining upgrade compatibility with older network profiles.
"""
from __future__ import annotations
import logging
import base64, hashlib, json, os, secrets, socket, sys, threading, time, uuid
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer, Signal, QObject
from cryptography.fernet import Fernet
from .db import *
from .config import load as load_config, save as save_config
from .secrets import load_database_secret, save_database_secret


_LOG = logging.getLogger(__name__)
PAIR_PORT=47821
PAIR_MAGIC='DPN_AQUA_LABS_V27'

V27_STYLE=r'''
QFrame#v27Hero{background:#0A1520;border:1px solid #29566F;border-radius:16px}
QFrame#v27Good{background:#0A1D15;border:1px solid #246744;border-radius:13px}
QFrame#v27Warn{background:#21170B;border:1px solid #765221;border-radius:13px}
QFrame#v27Action{background:#10131B;border:1px solid #303A4A;border-radius:14px}
QLabel#v27Big{font-size:20px;font-weight:900}
QLabel#v27Code{font-size:34px;font-weight:900;letter-spacing:5px;color:#C4B5FD}
'''

def _ver():
    try:return (Path(__file__).resolve().parents[1]/'VERSION').read_text().strip()
    except:return '2.7.0'

def _key(pin,store_id):
    raw=hashlib.sha256((str(pin)+'|'+str(store_id)).encode()).digest()
    return base64.urlsafe_b64encode(raw)

def _encrypt(profile,pin,store_id):
    return Fernet(_key(pin,store_id)).encrypt(json.dumps(profile).encode()).decode()

def _decrypt(token,pin,store_id):
    return json.loads(Fernet(_key(pin,store_id)).decrypt(token.encode()).decode())

def _lan_ip():
    try:
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect(('8.8.8.8',80));ip=s.getsockname()[0];s.close();return ip
    except:return socket.gethostbyname(socket.gethostname())

def _shareable_db_host(cfg):
    """Return an address another store computer can actually reach.

    The Hub itself intentionally stores 127.0.0.1 as its DB host for reliable
    local startup.  Pairing must never hand that loopback address to another PC.
    A non-Hub workstation already has the Hub LAN address, so keep it.
    """
    host=str(cfg.get('host') or '').strip()
    if not host or host in {'127.0.0.1','localhost','::1'}:
        return _lan_ip()
    return host

class _Bridge(QObject):
    offer=Signal(dict)
    paired=Signal(dict)
    error=Signal(str)

class PairHost:
    def __init__(self,selfref,pin,seconds=600):
        self.selfref=selfref;self.pin=pin;self.until=time.time()+seconds;self.stop_evt=threading.Event();self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def close(self):self.stop_evt.set()
    def run(self):
        cfg=self.selfref.config.get('network',{});store_id=cfg.get('store_id') or hashlib.sha1((self.selfref.config.get('facility_name','DPN Aqua Labs')+'|'+cfg.get('host','')).encode()).hexdigest()[:12]
        sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try:sock.bind(('',PAIR_PORT));sock.settimeout(1)
        except Exception:return
        while not self.stop_evt.is_set() and time.time()<self.until:
            try:data,addr=sock.recvfrom(65535);msg=json.loads(data.decode())
            except socket.timeout:continue
            except Exception:continue
            if msg.get('magic')!=PAIR_MAGIC:continue
            if msg.get('op')=='discover':
                out={'magic':PAIR_MAGIC,'op':'offer','store_id':store_id,'facility':self.selfref.config.get('facility_name','DPN Aqua Labs'),'host':_shareable_db_host(cfg),'node':cfg.get('node_name','Store Hub'),'version':_ver(),'pairing':True}
                try:sock.sendto(json.dumps(out).encode(),addr)
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            elif msg.get('op')=='pair' and str(msg.get('pin',''))==str(self.pin):
                try:secret=load_database_secret()
                except:secret={}
                if cfg.get('mode')=='embedded_hub':
                    network_profile={'mode':'embedded_client','host':_shareable_db_host(cfg),'port':int(cfg.get('port',47822)),'database':'dpn_aqua_labs','username':'embedded','password':secret.get('password',''),'sslmode':'none','sync_interval_ms':int(cfg.get('sync_interval_ms',1500)),'store_id':store_id}
                else:
                    network_profile={'mode':'network','host':_shareable_db_host(cfg),'port':int(cfg.get('port',5432)),'database':cfg.get('database','dpn_aqua_labs'),'username':cfg.get('username') or secret.get('username') or 'dpn_aqua','password':secret.get('password',''),'sslmode':cfg.get('sslmode','prefer'),'sync_interval_ms':int(cfg.get('sync_interval_ms',2000)),'store_id':store_id}
                profile={'facility_name':self.selfref.config.get('facility_name','DPN Aqua Labs'),'network':network_profile}
                out={'magic':PAIR_MAGIC,'op':'paired','store_id':store_id,'token':_encrypt(profile,self.pin,store_id)}
                try:sock.sendto(json.dumps(out).encode(),addr)
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        sock.close()

def v27_discover(self):
    self.v27_store_list.clear();self.v27_store_offers=[];self.v27_find_state.setText('Searching the local store network…')
    def work():
        sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1);sock.settimeout(.8)
        msg=json.dumps({'magic':PAIR_MAGIC,'op':'discover'}).encode()
        try:
            sock.sendto(msg,('<broadcast>',PAIR_PORT));start=time.time();seen=set()
            while time.time()-start<2.5:
                try:data,addr=sock.recvfrom(65535);o=json.loads(data.decode())
                except socket.timeout:continue
                except:continue
                if o.get('magic')==PAIR_MAGIC and o.get('op')=='offer' and o.get('store_id') not in seen:
                    seen.add(o.get('store_id'));o['_addr']=addr[0];self.v27_bridge.offer.emit(o)
        finally:sock.close()
    threading.Thread(target=work,daemon=True).start()

def _offer(self,o):
    self.v27_store_offers.append(o);self.v27_store_list.addItem(f"{o.get('facility')}  •  {o.get('node')}  •  {o.get('_addr')}")
    self.v27_find_state.setText(f"Found {len(self.v27_store_offers)} DPN Aqua Labs store network(s).")

def v27_join_selected(self):
    row=self.v27_store_list.currentRow()
    if row<0 or row>=len(self.v27_store_offers):QMessageBox.information(self,'Join Store','Select a discovered store first.');return
    offer=self.v27_store_offers[row];pin,ok=QInputDialog.getText(self,'Pair Workstation','Enter the 6-digit pairing code shown on an already connected DPN Aqua Labs workstation:',QLineEdit.Normal)
    if not ok:return
    pin=pin.strip()
    if len(pin)!=6 or not pin.isdigit():QMessageBox.warning(self,'Pair Workstation','Pairing codes contain exactly 6 digits.');return
    self.v27_find_state.setText('Pairing securely…')
    def work():
        sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.settimeout(4)
        try:
            sock.sendto(json.dumps({'magic':PAIR_MAGIC,'op':'pair','pin':pin}).encode(),(offer.get('_addr') or offer.get('host'),PAIR_PORT));data,_=sock.recvfrom(65535);resp=json.loads(data.decode())
            if resp.get('op')!='paired':raise RuntimeError('The host did not approve pairing.')
            prof=_decrypt(resp['token'],pin,resp['store_id']);self.v27_bridge.paired.emit(prof)
        except Exception as ex:self.v27_bridge.error.emit(str(ex))
        finally:sock.close()
    threading.Thread(target=work,daemon=True).start()

def _paired(self,prof):
    cfg=load_config();net=cfg.setdefault('network',{})
    keep_id=str(net.get('node_id') or '').strip()
    if not keep_id:
        host=(os.environ.get('COMPUTERNAME') or socket.gethostname() or 'TERM').upper()
        host=''.join(ch for ch in host if ch.isalnum() or ch in '-_')[:24] or 'TERM'
        keep_id=f'TERM-{host}-{uuid.uuid4().hex[:12].upper()}'
    keep_name=net.get('node_name') or (os.environ.get('COMPUTERNAME') or socket.gethostname())
    keep_role=net.get('node_role') or 'Register'
    incoming=dict(prof['network'])
    # Persist the built-in Hub key in the protected credential store.  Older
    # builds left it only in config.json, which made the DB work in some upgrade
    # paths while the dedicated heartbeat channel had no usable key.
    incoming_secret=str(incoming.pop('password','') or '')
    net.update(incoming);net['node_id']=keep_id;net['node_name']=keep_name;net['node_role']=keep_role
    if incoming_secret:
        save_database_secret('embedded' if net.get('mode')=='embedded_client' else net.get('username','dpn_aqua'),incoming_secret)
    net.pop('password',None)
    cfg['facility_name']=prof.get('facility_name','DPN Aqua Labs');cfg['setup_complete']=True;save_config(cfg)
    QMessageBox.information(self,'Workstation Paired','This computer is now paired with the store network.\n\nNo database server address, username, or password had to be typed manually.\n\nRestart DPN Aqua Labs to begin using live shared store data.')
    self.v27_find_state.setText('PAIRED • Restart DPN Aqua Labs')

def v27_enable_pairing(self):
    if DATABASE_MODE!='network':QMessageBox.information(self,'Pairing','This workstation must already be connected to Store Network mode before it can pair other computers.');return
    if getattr(self,'_v27_pair_host',None):self._v27_pair_host.close()
    pin=f'{secrets.randbelow(1000000):06d}';self._v27_pair_pin=pin;self._v27_pair_until=time.time()+600;self._v27_pair_host=PairHost(self,pin,600)
    self.v27_pair_code.setText(pin);self.v27_pair_state.setText('PAIRING OPEN • 10 MINUTES');self.v27_pair_state.setStyleSheet('font-weight:900;color:#86EFAC')
    # v2.14: Android/PWA scanners use this exact same temporary code. Persist
    # only its SHA-256 digest so the separate Hub mobile API process can verify it.
    try:
        from .mobile_api import open_mobile_pairing
        host=_shareable_db_host(self.config.get('network',{}))
        open_mobile_pairing(pin,self._v27_pair_until,self.config.get('facility_name','DPN Aqua Labs'),host)
    except Exception as exc:_LOG.debug('Could not open mobile pairing window',exc_info=exc)
    if hasattr(self,'v297_pair_code'): self.v297_pair_code.setText(pin)
    if hasattr(self,'v297_pair_state'):
        self.v297_pair_state.setText('PAIRING OPEN • 10 MINUTES');self.v297_pair_state.setStyleSheet('font-weight:900;color:#86EFAC')
    self.v27_pair_timer.start(1000)

def v27_stop_pairing(self):
    if getattr(self,'_v27_pair_host',None):self._v27_pair_host.close();self._v27_pair_host=None
    self.v27_pair_code.setText('------');self.v27_pair_state.setText('PAIRING CLOSED')
    if hasattr(self,'v297_pair_code'): self.v297_pair_code.setText('------')
    if hasattr(self,'v297_pair_state'): self.v297_pair_state.setText('PAIRING CLOSED');self.v297_pair_state.setStyleSheet('font-weight:900;color:#FBBF24')
    self.v27_pair_timer.stop()
    try:
        from .mobile_api import close_mobile_pairing
        close_mobile_pairing()
    except Exception as exc:_LOG.debug('Could not close mobile pairing window',exc_info=exc)

def v27_pair_tick(self):
    left=max(0,int(getattr(self,'_v27_pair_until',0)-time.time()))
    if left<=0:v27_stop_pairing(self)
    elif hasattr(self,'v27_pair_state'):
        text=f'PAIRING OPEN • {left//60:02d}:{left%60:02d}'
        self.v27_pair_state.setText(text)
        if hasattr(self,'v297_pair_state'): self.v297_pair_state.setText(text)

def v27_refresh_live_network(self):
    """Populate the legacy Live Store Network table from current presence.

    v2.10.3 removed the old v2.6 terminal painter when presence moved to the
    application-level Hub heartbeat. The v2.7 page still claimed v2.6 painted
    this table, leaving it permanently blank. Upgraded layouts now consume the
    exact same authoritative snapshot as Terminal Command Center.
    """
    table=getattr(self,'v26_nodes',None)
    if table is None:return
    try:
        from .presence import force_presence_now
        from .modern_ui_v2108 import _presence_snapshot, _normalize_terminal
        user=str(getattr(getattr(self,'e',None),'name','') or '')
        force_presence_now(user)
        now,raw,error=_presence_snapshot()
        rows=[_normalize_terminal(now,x) for x in raw]
        rows.sort(key=lambda x:(0 if str(x.get('node_role','')).lower()=='store hub' else 1,str(x.get('node_name') or '').casefold(),str(x.get('computer_name') or '').casefold(),str(x.get('node_id') or '')))
        table.setSortingEnabled(False);table.setRowCount(len(rows))
        for r,x in enumerate(rows):
            vals=[x.get('node_name') or 'POS Terminal',x.get('node_role') or 'Register',x.get('computer_name') or '',x.get('last_user') or '—',x.get('app_version') or '—',x.get('last_seen_text') or '—',x.get('state') or 'SIGNED OUT']
            for c,val in enumerate(vals):
                item=table.item(r,c) or QTableWidgetItem()
                item.setText(str(val));item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if c==0:item.setData(Qt.UserRole,str(x.get('node_id') or ''))
                table.setItem(r,c,item)
        table.setToolTip(error or 'Terminal data is sourced from the authoritative Store Hub presence registry.')
    except Exception as ex:
        _LOG.error('Legacy Live Store Network refresh failed: %s',ex,exc_info=ex)
        # A running workstation must never render a completely blank network.
        try:
            from .presence import local_terminal_snapshot
            x=local_terminal_snapshot();table.setRowCount(1)
            vals=[x.get('node_name') or 'POS Terminal',x.get('node_role') or 'Register',x.get('computer_name') or '',x.get('last_user') or '—',x.get('app_version') or '—','NOW',x.get('state') or 'SIGNED OUT']
            for c,val in enumerate(vals):
                item=QTableWidgetItem(str(val));item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if c==0:item.setData(Qt.UserRole,str(x.get('node_id') or ''))
                table.setItem(0,c,item)
            table.setToolTip(str(ex))
        except Exception as fallback_ex:
            _LOG.error('Legacy Live Store Network recovery failed: %s',fallback_ex,exc_info=fallback_ex)

def v27_sync_now(self):
    try:self.v26_sync_tick();v27_refresh_live_network(self);self.refresh();QMessageBox.information(self,'Live Sync','This workstation refreshed from the central store database successfully.')
    except Exception as ex:QMessageBox.critical(self,'Live Sync',str(ex))

def v27_disconnect_terminal(self):
    if not hasattr(self,'v26_nodes'):return
    r=self.v26_nodes.currentRow()
    if r<0:QMessageBox.information(self,'Terminal Management','Select a terminal first.');return
    item=self.v26_nodes.item(r,0);nid=item.data(Qt.UserRole) if item else None
    if not nid:return
    with Session() as s:
        node=s.query(StoreNode).filter_by(node_id=str(nid)).first()
        if node is None:
            try:node=s.get(StoreNode,int(nid))
            except Exception:node=None
        if node:node.active=False;s.commit()
    v27_refresh_live_network(self);self.refresh()


# v2.7 compatibility text retained for historical regression checks and pairing
# documentation: Store Network Center | Open Pairing for 10 Minutes | Find My Store
def network_center_v27(self):
    """Compatibility entry point that always builds the authoritative terminal admin UI.

    IMPORTANT: v2.7's build() creates Store Network directly instead of calling
    self.page().  That bypassed every later page-routing overlay and is why the
    v2.11.4 administration controls existed in source but never appeared in the
    running application.  Keep this lazy import here so the legacy construction
    path itself now creates the current Terminal Command Center.
    """
    from .modern_ui_v2108 import network_center_v2108
    return network_center_v2108(self)

def page_v27(self,n):
    if n=='Store Network':return network_center_v27(self)
    return self._v27_old_page(n)

def refresh_v27(self):
    self._v27_old_refresh()
    if hasattr(self,'v26_nodes'):
        v27_refresh_live_network(self)

def apply_modern_ui_v27(Main):
    mod=sys.modules.get(Main.__module__)
    if mod and V27_STYLE not in mod.STYLE:mod.STYLE+=V27_STYLE
    Main._v27_old_page=Main.page;Main._v27_old_refresh=Main.refresh
    old_build=Main.build
    def build(self):
        # Insert new Store Network page into navigation/build without destabilizing old page chain.
        old_build(self)
        if 'Store Network' not in self.pages:
            self.add('Store Network',network_center_v27(self))
            # Add a prominent nav button near admin controls; layout safely appends if exact insertion unavailable.
            try:
                btn=QPushButton('Store Network');btn.setObjectName('nav');btn.setCheckable(True);btn.clicked.connect(lambda checked:self.go('Store Network'));self.nav_buttons['Store Network']=btn
                # sidebar nav parent layout is not retained by legacy shell, so expose via top status click alternative only.
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    Main.build=build;Main.page=page_v27;Main.refresh=refresh_v27
    old_init=Main.__init__
    def init(self,*a,**kw):
        self.v27_bridge=_Bridge();self.v27_bridge.offer.connect(lambda o:_offer(self,o));self.v27_bridge.paired.connect(lambda p:_paired(self,p));self.v27_bridge.error.connect(lambda e:(setattr(self.v27_find_state,'text','') if False else QMessageBox.critical(self,'Pairing Failed',e)))
        self.v27_store_offers=[];self._v27_pair_host=None
        old_init(self,*a,**kw)
        self.v27_pair_timer=QTimer(self);self.v27_pair_timer.timeout.connect(lambda:v27_pair_tick(self))
        # Turn the network status badge into a shortcut to network center.
        try:
            self.v26_sync_badge.setToolTip('Double-click to open Store Network Center')
            self.v26_sync_badge.mouseDoubleClickEvent=lambda ev:self.go('Store Network')
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    Main.__init__=init
    Main.v27_discover=v27_discover;Main.v27_join_selected=v27_join_selected;Main.v27_enable_pairing=v27_enable_pairing;Main.v27_stop_pairing=v27_stop_pairing;Main.v27_sync_now=v27_sync_now;Main.v27_refresh_live_network=v27_refresh_live_network
