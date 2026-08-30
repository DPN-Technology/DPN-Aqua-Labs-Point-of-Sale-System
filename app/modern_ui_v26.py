"""DPN Aqua Labs legacy multi-terminal networking compatibility layer.

Retains database-mode configuration, revision polling, secure credentials, shared
product images, connection testing, and migration support required by upgraded
installations. The current one-click Store Hub uses the encrypted built-in Hub.
"""
from __future__ import annotations
import logging
import os, socket, sys, time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer
from sqlalchemy import create_engine, select, text as sql_text
from sqlalchemy.orm import sessionmaker
from .db import *
from .config import load as load_config, save as save_config
from .secrets import load_database_secret, save_database_secret


_LOG = logging.getLogger(__name__)
V26_STYLE=r'''
QFrame#v26NetworkHero{background:#0B1420;border:1px solid #28455F;border-radius:15px}
QFrame#v26Live{background:#0A1E16;border:1px solid #276447;border-radius:12px}
QFrame#v26Local{background:#17131E;border:1px solid #433552;border-radius:12px}
QLabel#v26LiveText{font-size:14px;font-weight:900;color:#8CF0B5}
QLabel#v26WarnText{font-size:14px;font-weight:900;color:#FFD17A}
'''

def _remote_url(host,port,database,username,password,sslmode='prefer'):
    return f"postgresql+psycopg://{quote_plus(username)}:{quote_plus(password)}@{host}:{int(port)}/{quote_plus(database)}?sslmode={sslmode}"

def _current_secret_password():
    try:return load_database_secret().get('password','')
    except Exception:return ''

def _network_cfg_from_widgets(self):
    label=self.v26_mode.currentText()
    current=str(self.config.get('network',{}).get('mode') or 'local')
    if label.startswith('Built-in Store Hub'):
        mode='embedded_hub'
    elif label.startswith('Paired Store Hub'):
        mode='embedded_client'
    elif label.startswith('Legacy PostgreSQL'):
        mode='network'
    elif label.startswith('Store Network'):
        # Backward compatibility for older UI text: never silently turn an
        # embedded Hub into PostgreSQL just because this page was opened.
        mode=current if current in {'embedded_hub','embedded_client'} else 'network'
    else:
        mode='local'
    return {
        'mode':mode,
        'host':self.v26_host.text().strip() or '127.0.0.1',
        'port':self.v26_port.value(),
        'database':self.v26_database.text().strip() or 'dpn_aqua_labs',
        'username':self.v26_db_user.text().strip() or 'dpn_aqua',
        'password':self.v26_db_password.text(),
        'sslmode':self.v26_ssl.currentText(),
        'sync_interval_ms':self.v26_sync_interval.value(),
        'node_id':self.config.get('network',{}).get('node_id',''),
        'node_name':self.v26_node_name.text().strip() or (os.environ.get('COMPUTERNAME') or socket.gethostname()),
        'node_role':self.v26_node_role.currentText(),
    }

def _tcp_probe(host,port,timeout=1.5):
    try:
        with socket.create_connection((str(host),int(port)),timeout=timeout): return True,''
    except Exception as ex:return False,str(ex)

def _connection_candidates(self,n):
    cfg=load_config();hub=cfg.get('hub',{})
    local_role=(n.get('node_role')=='Store Hub' or hub.get('is_hub'))
    hosts=[]
    if local_role: hosts += ['127.0.0.1','localhost']
    hosts.append(n.get('host') or '127.0.0.1')
    # If the user is testing localhost manually, also try the canonical loopback.
    if str(n.get('host','')).lower() in {'localhost','::1'}: hosts.insert(0,'127.0.0.1')
    out=[]
    for h in hosts:
        if h and h not in out:out.append(h)
    return out

def v26_test_connection(self,quiet=False):
    n=_network_cfg_from_widgets(self)
    mode=n.get('mode','local')
    if mode=='local':
        if not quiet: QMessageBox.information(self,'Store Network','Local standalone mode uses this computer only.')
        return True
    password=n['password'] or _current_secret_password()
    if mode in {'embedded_hub','embedded_client'}:
        from .remote_sqlite import test_connection
        host='127.0.0.1' if mode=='embedded_hub' else (n.get('host') or '')
        port=int(n.get('port') or 47822)
        if not password:
            if not quiet: QMessageBox.critical(self,'Store Network','The secure Store Hub pairing key is missing. Re-create the Hub or pair this workstation again.')
            return False
        # A configured Hub may not have its background listener running yet.
        if mode=='embedded_hub':
            try: test_connection(host,port,password,timeout=1)
            except Exception:
                try:
                    import subprocess
                    args=[sys.executable,'--hub-server'] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).resolve().parents[1]/'launcher.py'),'--hub-server']
                    flags=(getattr(subprocess,'DETACHED_PROCESS',0)|getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)) if os.name=='nt' else 0
                    subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags)
                    time.sleep(1.2)
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        try:
            test_connection(host,port,password,timeout=4)
            self.v26_test_state.setText('CONNECTED • BUILT-IN HUB');self.v26_test_state.setObjectName('v26LiveText');self.v26_test_state.style().polish(self.v26_test_state)
            if not quiet: QMessageBox.information(self,'Store Network',f'Built-in DPN Store Hub connection verified at {host}:{port}.\n\nPostgreSQL is not used by this connection.')
            return True
        except Exception as ex:
            self.v26_test_state.setText('HUB OFFLINE');self.v26_test_state.setObjectName('v26WarnText');self.v26_test_state.style().polish(self.v26_test_state)
            if not quiet: QMessageBox.critical(self,'Store Network',f'Could not connect to the built-in DPN Store Hub at {host}:{port}.\n\n{ex}\n\nThis connection does not use PostgreSQL. On the Hub PC, use Store Database Doctor → Auto Detect & Repair. On another PC, pair it again with Find My Store.')
            return False
    if not password:
        if not quiet:QMessageBox.critical(self,'Store Network','The legacy PostgreSQL database password is missing.')
        return False
    errors=[];probes=[];connected_host=None;version='PostgreSQL'
    for host in _connection_candidates(self,n):
        ok,why=_tcp_probe(host,n['port']);probes.append((host,ok,why))
        if not ok: errors.append(f'{host}:{n["port"]} TCP: {why}');continue
        eng=None
        try:
            eng=create_engine(_remote_url(host,n['port'],n['database'],n['username'],password,n['sslmode']),future=True,pool_pre_ping=True,connect_args={'connect_timeout':4})
            with eng.connect() as c:
                c.execute(sql_text('SELECT 1'));version=c.execute(sql_text('SELECT version()')).scalar() or 'PostgreSQL'
            connected_host=host;break
        except Exception as ex: errors.append(f'{host}:{n["port"]} PostgreSQL: {ex}')
        finally:
            if eng is not None:
                try:eng.dispose()
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    if connected_host:
        self.v26_test_state.setText('CONNECTED • '+str(version).split(',')[0][:80]);self.v26_test_state.setObjectName('v26LiveText');self.v26_test_state.style().polish(self.v26_test_state)
        if not quiet: QMessageBox.information(self,'Store Network',f'Legacy PostgreSQL connection successful through {connected_host}:{n["port"]}.')
        return True
    self.v26_test_state.setText('NOT CONNECTED');self.v26_test_state.setObjectName('v26WarnText');self.v26_test_state.style().polish(self.v26_test_state)
    if not quiet: QMessageBox.critical(self,'Store Network','Legacy PostgreSQL connection failed.\n\n'+'\n'.join(errors[-4:]))
    return False

def v26_save_network(self):
    n=_network_cfg_from_widgets(self)
    if n['mode'] in {'network','embedded_hub','embedded_client'} and not v26_test_connection(self): return
    # Keep credentials in Windows-protected secret storage, never in config.json.
    secret_value=n.pop('password','') or _current_secret_password()
    if secret_value:
        save_database_secret('embedded' if n['mode'] in {'embedded_hub','embedded_client'} else n.get('username','dpn_aqua'), secret_value)
    cfg=load_config(); cfg['facility_name']=self.v26_facility.text().strip() or 'DPN Aqua Labs'; cfg['network']=n; cfg['setup_complete']=True
    if n['mode']=='embedded_hub': cfg.setdefault('hub',{})['is_hub']=True
    save_config(cfg); self.config=cfg
    QMessageBox.information(self,'Store Network','Network settings saved securely.\n\nRestart DPN Aqua Labs on this workstation for the database mode change to take effect.')

def v26_migrate_local(self):
    if DATABASE_MODE!='local':
        QMessageBox.information(self,'Migration','This tool is only available while this workstation is running in Local mode.');return
    if not self.v26_mode.currentText().startswith('Store Network'):
        QMessageBox.information(self,'Migration','Select Store Network and enter the central server connection first.');return
    if not v26_test_connection(self,quiet=True):
        QMessageBox.critical(self,'Migration','The central store database could not be reached.');return
    if QMessageBox.question(self,'Migrate Store Data','Copy ALL current local store data to the central network database?\n\nUse this once when creating the shared store database. The destination must be empty.',QMessageBox.Yes|QMessageBox.No)!=QMessageBox.Yes:return
    n=_network_cfg_from_widgets(self);url=_remote_url(n['host'],n['port'],n['database'],n['username'],n['password'] or _current_secret_password(),n['sslmode'])
    remote=create_engine(url,future=True,pool_pre_ping=True)
    try:
        Base.metadata.create_all(remote)
        # Safety: refuse to overwrite an already initialized business database.
        with remote.connect() as rc:
            existing=rc.execute(sql_text('SELECT COUNT(*) FROM employees')).scalar() or 0
        if existing:
            QMessageBox.critical(self,'Migration','The network database already contains employees/data. Migration was stopped to prevent duplicates.');return
        local=create_engine(f'sqlite:///{DB}',future=True)
        Base.metadata.create_all(local)
        # Import legacy v2.3-v2.5 local product images into ProductAsset before copy,
        # so every network terminal receives the same imagery after migration.
        try:
            LocalSession=sessionmaker(bind=local,expire_on_commit=False)
            with LocalSession() as ls:
                for prof in ls.query(ProductProfile).all():
                    if not prof.image_path or not Path(prof.image_path).exists(): continue
                    asset=ls.query(ProductAsset).filter_by(product_id=prof.product_id).first()
                    if asset and asset.image_data: continue
                    path=Path(prof.image_path);data=path.read_bytes()
                    if len(data)>12*1024*1024: continue
                    if not asset: asset=ProductAsset(product_id=prof.product_id);ls.add(asset)
                    asset.filename=path.name;asset.mime_type={'.png':'image/png','.webp':'image/webp','.bmp':'image/bmp'}.get(path.suffix.lower(),'image/jpeg');asset.image_data=data;asset.updated_at=datetime.now()
                ls.info['skip_revision']=True;ls.commit()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        copied=0
        with local.connect() as lc, remote.begin() as rc:
            for table in Base.metadata.sorted_tables:
                rows=[dict(r) for r in lc.execute(select(table)).mappings().all()]
                if rows:
                    rc.execute(table.insert(),rows);copied+=len(rows)
            # PostgreSQL sequences do not automatically advance after explicit ID migration.
            for table in Base.metadata.sorted_tables:
                if 'id' not in table.c: continue
                try:
                    rc.execute(sql_text(f"SELECT setval(pg_get_serial_sequence('{table.name}','id'), COALESCE((SELECT MAX(id) FROM {table.name}),1), true)"))
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        local.dispose()
        QMessageBox.information(self,'Migration Complete',f'Copied {copied:,} records to the central DPN Aqua Labs database.\n\nNow click Save Network Settings and restart this workstation. Configure every other POS computer with the same server settings.')
    except Exception as ex:
        QMessageBox.critical(self,'Migration Failed',f'No automatic cleanup was performed. Review the destination before trying again.\n\n{ex}')
    finally:remote.dispose()

def system_setup_v26(self):
    w,l=self.page_shell('System Setup & Store Network','Configure this workstation, central multi-terminal database, live synchronization and store identity')
    net=self.config.get('network',{});secret=_current_secret_password()
    hero=QFrame();hero.setObjectName('v26NetworkHero');h=QHBoxLayout(hero);h.setContentsMargins(18,14,18,14);copy=QVBoxLayout();a=QLabel('MULTI-TERMINAL STORE DATA');a.setObjectName('section');copy.addWidget(a);b=QLabel('Every register, office PC and stockroom workstation can operate against one central DPN Aqua Labs database. Changes are visible across connected devices automatically.');b.setObjectName('subtitle');b.setWordWrap(True);copy.addWidget(b);h.addLayout(copy,1);self.v26_test_state=QLabel('LIVE NETWORK' if DATABASE_MODE=='network' else 'LOCAL MODE');self.v26_test_state.setObjectName('v26LiveText' if DATABASE_MODE=='network' else 'v26WarnText');h.addWidget(self.v26_test_state);l.addWidget(hero)

    split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False)
    left=QFrame();left.setObjectName('card');lv=QVBoxLayout(left);lv.setContentsMargins(16,14,16,16);t=QLabel('Workstation & Database');t.setObjectName('section');lv.addWidget(t);form=QFormLayout()
    self.v26_facility=QLineEdit(self.config.get('facility_name','DPN Aqua Labs'));form.addRow('Facility',self.v26_facility)
    self.v26_mode=QComboBox();self.v26_mode.addItems(['Local Standalone (SQLite)','Built-in Store Hub (Recommended)','Paired Store Hub Workstation','Legacy PostgreSQL (Advanced)']);mode_map={'local':0,'embedded_hub':1,'embedded_client':2,'network':3};self.v26_mode.setCurrentIndex(mode_map.get(str(net.get('mode') or 'local'),0));form.addRow('Data Mode',self.v26_mode)
    self.v26_node_name=QLineEdit(net.get('node_name') or (os.environ.get('COMPUTERNAME') or socket.gethostname()));form.addRow('Terminal Name',self.v26_node_name)
    self.v26_node_role=QComboBox();self.v26_node_role.addItems(['Register','Manager Station','Stockroom','Aquatics Desk','Office/Admin','Receiving','Service Desk']);self.v26_node_role.setCurrentText(net.get('node_role','Register'));form.addRow('Terminal Role',self.v26_node_role)
    self.v26_host=QLineEdit(str(net.get('host','127.0.0.1')));form.addRow('Hub / Database Server',self.v26_host)
    self.v26_port=QSpinBox();self.v26_port.setRange(1,65535);self.v26_port.setValue(int(net.get('port',5432)));form.addRow('Hub / Database Port',self.v26_port)
    self.v26_database=QLineEdit(net.get('database','dpn_aqua_labs'));form.addRow('Database',self.v26_database)
    self.v26_db_user=QLineEdit(net.get('username','dpn_aqua'));form.addRow('Database User',self.v26_db_user)
    self.v26_db_password=QLineEdit();self.v26_db_password.setEchoMode(QLineEdit.Password);self.v26_db_password.setText(secret);form.addRow('Database Password',self.v26_db_password)
    self.v26_ssl=QComboBox();self.v26_ssl.addItems(['prefer','require','verify-ca','verify-full','disable']);self.v26_ssl.setCurrentText(net.get('sslmode','prefer'));form.addRow('SSL Mode',self.v26_ssl)
    self.v26_sync_interval=QSpinBox();self.v26_sync_interval.setRange(1000,15000);self.v26_sync_interval.setSingleStep(500);self.v26_sync_interval.setSuffix(' ms');self.v26_sync_interval.setValue(int(net.get('sync_interval_ms',2000)));form.addRow('Live Refresh',self.v26_sync_interval)

    # v2.9.7: Built-in Store Hub users must never be asked for PostgreSQL-style credentials.
    self.v26_db_form=form
    self.v26_legacy_db_widgets=[self.v26_database,self.v26_db_user,self.v26_db_password,self.v26_ssl]
    self.v26_hub_endpoint_widgets=[self.v26_host,self.v26_port]
    def _update_engine_fields(*_):
        mode=self.v26_mode.currentText()
        legacy=mode.startswith('Legacy PostgreSQL')
        local=mode.startswith('Local Standalone')
        for widget in self.v26_legacy_db_widgets:
            widget.setVisible(legacy)
            label=form.labelForField(widget)
            if label: label.setVisible(legacy)
        for widget in self.v26_hub_endpoint_widgets:
            widget.setVisible(not local)
            label=form.labelForField(widget)
            if label: label.setVisible(not local)
        if mode.startswith('Built-in Store Hub'):
            if self.v26_host.text().strip() in {'','localhost'}: self.v26_host.setText('127.0.0.1')
            if self.v26_port.value()==5432: self.v26_port.setValue(47822)
        elif mode.startswith('Paired Store Hub') and self.v26_port.value()==5432:
            self.v26_port.setValue(47822)
    self.v26_mode.currentIndexChanged.connect(_update_engine_fields);_update_engine_fields()

    lv.addLayout(form);buttons=QHBoxLayout();test=QPushButton('Test Connection');test.clicked.connect(lambda:v26_test_connection(self));buttons.addWidget(test);mig=QPushButton('Migrate Local Data → Network');mig.clicked.connect(lambda:v26_migrate_local(self));mig.setEnabled(DATABASE_MODE=='local');buttons.addWidget(mig);buttons.addStretch();save=QPushButton('Save Network Settings');save.setObjectName('primary');save.clicked.connect(lambda:v26_save_network(self));buttons.addWidget(save);lv.addLayout(buttons);split.addWidget(left)

    right=QFrame();right.setObjectName('card');rv=QVBoxLayout(right);rv.setContentsMargins(16,14,16,16);t=QLabel('Terminal Management');t.setObjectName('section');rv.addWidget(t);d=QLabel('Live terminal presence, signed-in users, terminal naming and remote controls are managed in one authoritative Terminal Command Center. The old duplicate terminal table was removed to prevent competing refresh loops.');d.setObjectName('subtitle');d.setWordWrap(True);rv.addWidget(d);open_center=QPushButton('Open Terminal Command Center');open_center.setObjectName('primary');open_center.clicked.connect(lambda:self.go('Store Network'));rv.addWidget(open_center);rv.addStretch();split.addWidget(right);split.setSizes([720,540]);l.addWidget(split,1)

    info=QFrame();info.setObjectName('card');iv=QVBoxLayout(info);x=QLabel('Deployment model');x.setObjectName('section');iv.addWidget(x);y=QLabel('Recommended: one always-on computer runs the built-in encrypted DPN Store Hub. Other DPN Aqua Labs workstations pair to it over the private store LAN. PostgreSQL is not required for the built-in Hub. The SQLite database stays local to the Hub and is never placed on a Windows network share.');y.setObjectName('subtitle');y.setWordWrap(True);iv.addWidget(y);l.addWidget(info);return w

def v26_sync_tick(self):
    if DATABASE_MODE!='network':return
    try:
        with Session() as s:
            row=s.get(StoreRevision,1);rev=row.revision if row else 0
        old=getattr(self,'_v26_revision',None);self._v26_revision=rev
        if old is not None and rev!=old:self.refresh()
        # v2.10.3: terminal heartbeat is application-level (app.presence), not GUI-session-owned.
        if hasattr(self,'v26_sync_badge'):self.v26_sync_badge.setText(f'LIVE SYNC • R{rev}')
    except Exception:
        if hasattr(self,'v26_sync_badge'):self.v26_sync_badge.setText('SYNC OFFLINE')

def refresh_v26(self):
    self._v26_old_refresh()

def page_v26(self,n):
    if n=='System Setup':return system_setup_v26(self)
    return self._v26_old_page(n)

def apply_modern_ui_v26(Main):
    mod=sys.modules.get(Main.__module__)
    if mod and V26_STYLE not in mod.STYLE:mod.STYLE+=V26_STYLE
    Main._v26_old_page=Main.page;Main._v26_old_refresh=Main.refresh
    old_init=Main.__init__
    def init(self,*a,**kw):
        old_init(self,*a,**kw)
        self.v26_sync_badge=QLabel('LIVE SYNC' if DATABASE_MODE=='network' else 'LOCAL DATA');self.v26_sync_badge.setStyleSheet('font-weight:900;padding:4px 10px;border-radius:8px;background:#111722;color:#A7F3D0' if DATABASE_MODE=='network' else 'font-weight:900;padding:4px 10px;color:#D8B4FE')
        try:self.statusBar().addPermanentWidget(self.v26_sync_badge)
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        if DATABASE_MODE=='network':
            self._v26_revision=None;self._v26_last_heartbeat=0;self.v26_sync_timer=QTimer(self);self.v26_sync_timer.timeout.connect(lambda:v26_sync_tick(self));self.v26_sync_timer.start(max(1000,int(self.config.get('network',{}).get('sync_interval_ms',2000))));v26_sync_tick(self)
    Main.__init__=init;Main.page=page_v26;Main.refresh=refresh_v26
    Main.v26_test_connection=v26_test_connection;Main.v26_save_network=v26_save_network;Main.v26_migrate_local=v26_migrate_local;Main.v26_sync_tick=v26_sync_tick
