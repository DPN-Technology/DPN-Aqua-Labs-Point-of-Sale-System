"""DPN Aqua Labs Store Hub deployment compatibility layer.

The active one-click workflow creates the self-contained encrypted built-in Store
Hub. Older PostgreSQL bootstrap helpers remain only for upgrade/repair compatibility
and are not used by the normal Hub wizard.
"""
from __future__ import annotations
import logging
import ipaddress, json, os, secrets, shutil, socket, subprocess, sys, tempfile, threading, time
from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Signal, QObject
from sqlalchemy import create_engine, select, text as sql_text
from sqlalchemy.orm import sessionmaker
from .db import *
from .config import load as load_config, save as save_config
from .secrets import save_database_secret, save_hub_admin_secret
from .modern_ui_v26 import _remote_url

from .ui_safety import fit_dialog_to_screen

_LOG = logging.getLogger(__name__)
V28_STYLE=r'''
QFrame#v28HubHero{background:#0B1722;border:1px solid #35647D;border-radius:18px}
QFrame#v28Step{background:#10151E;border:1px solid #334155;border-radius:14px}
QFrame#v28Success{background:#091D15;border:1px solid #25734A;border-radius:14px}
QLabel#v28Title{font-size:22px;font-weight:950}
QLabel#v28StepNum{font-size:18px;font-weight:950;color:#C4B5FD}
QLabel#v28Status{font-size:14px;font-weight:900;color:#86EFAC}
'''

def _find_pg_bin():
    candidates=[]
    for root in [Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'PostgreSQL',Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'PostgreSQL']:
        if root.exists():
            for p in root.glob('*/bin/psql.exe'):
                try:major=int(p.parents[1].name)
                except:major=0
                candidates.append((major,p.parent))
    if candidates:return str(sorted(candidates,reverse=True)[0][1])
    p=shutil.which('psql')
    return str(Path(p).parent) if p else ''


def _lan_ip_and_subnet():
    ip='127.0.0.1';subnet='samenet'
    try:
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect(('8.8.8.8',80));ip=s.getsockname()[0];s.close()
        # Display-only subnet approximation. PostgreSQL itself uses the safer HBA keyword "samenet".
        subnet=str(ipaddress.ip_network(ip+'/24',strict=False))
    except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    return ip,subnet

def _ps_quote(v:str)->str:return str(v).replace("'","''")

def _make_bootstrap_script(opts:dict, script_path:Path, result_path:Path):
    # Secrets are only in this temporary script. The application deletes it immediately after execution.
    app_pw=_ps_quote(opts['app_password']);admin_pw=_ps_quote(opts['admin_password']);db=_ps_quote(opts['database']);app_user=_ps_quote(opts['username'])
    backup_dir=_ps_quote(str(opts['backup_dir']));result=_ps_quote(str(result_path));port=int(opts['port']);ret=int(opts['retention_days']);backup_time=_ps_quote(opts['backup_time'])
    script=f'''$ErrorActionPreference = "Stop"
$ResultPath = '{result}'
function Write-Result($ok,$message,$pgbin="",$service="") {{
  @{{ok=$ok;message=$message;pgbin=$pgbin;service=$service}} | ConvertTo-Json | Set-Content -Encoding UTF8 $ResultPath
}}
try {{
  $identity=[Security.Principal.WindowsIdentity]::GetCurrent()
  $principal=New-Object Security.Principal.WindowsPrincipal($identity)
  if(-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){{ throw "Administrator approval is required to create the Store Hub." }}

  $pg = @(Get-ChildItem "C:\\Program Files\\PostgreSQL\\*\\bin\\psql.exe" -ErrorAction SilentlyContinue; Get-ChildItem "C:\\Program Files (x86)\\PostgreSQL\\*\\bin\\psql.exe" -ErrorAction SilentlyContinue) | Sort-Object FullName -Descending | Select-Object -First 1
  if(-not $pg) {{
    # WinGet occasionally receives HTTP 403 (0x80190193) from the upstream EDB
    # PostgreSQL download. Try WinGet first, then fall back to a pinned official
    # EnterpriseDB installer with SHA-256 verification.
    $wingetExit=$null
    if(Get-Command winget.exe -ErrorAction SilentlyContinue) {{
      try {{ winget source update | Out-Host }} catch {{ }}
      winget install --id PostgreSQL.PostgreSQL.16 --exact --silent --accept-package-agreements --accept-source-agreements --override "--mode unattended --unattendedmodeui none --superpassword {admin_pw} --servicepassword {admin_pw} --serverport {port}" | Out-Host
      $wingetExit=$LASTEXITCODE
    }}
    if($wingetExit -ne 0) {{
      $installerUrl='https://get.enterprisedb.com/postgresql/postgresql-16.15-1-windows-x64.exe'
      $installerSha='DE926FEFAD00E313E212CD438C0F04BF033E200099AD56C012724EFCEBED79F2'
      $installer=Join-Path $env:TEMP 'dpn-postgresql-16.15-1-windows-x64.exe'
      Remove-Item $installer -Force -ErrorAction SilentlyContinue
      $downloaded=$false
      if(Get-Command curl.exe -ErrorAction SilentlyContinue) {{
        & curl.exe -fL --retry 3 --retry-delay 2 -A "Mozilla/5.0 DPN-Aqua-Labs-Store-Hub" -o $installer $installerUrl | Out-Host
        if($LASTEXITCODE -eq 0 -and (Test-Path $installer)) {{ $downloaded=$true }}
      }}
      if(-not $downloaded) {{
        try {{
          Invoke-WebRequest -UseBasicParsing -Uri $installerUrl -OutFile $installer -Headers @{{'User-Agent'='Mozilla/5.0 DPN-Aqua-Labs-Store-Hub'}}
          if(Test-Path $installer) {{ $downloaded=$true }}
        }} catch {{ }}
      }}
      if(-not $downloaded) {{
        $detail=if($wingetExit -eq -2145844845){{'WinGet returned 0x80190193 (HTTP 403 from the PostgreSQL download host).'}}elseif($null -ne $wingetExit){{"WinGet exit code: $wingetExit."}}else{{'WinGet is unavailable.'}}
        throw "$detail The direct official PostgreSQL download also failed. Check Internet/proxy filtering for get.enterprisedb.com, then run Create Store Hub again."
      }}
      $actual=(Get-FileHash -Algorithm SHA256 $installer).Hash.ToUpperInvariant()
      if($actual -ne $installerSha) {{ Remove-Item $installer -Force -ErrorAction SilentlyContinue; throw "PostgreSQL installer integrity check failed. Expected SHA-256 $installerSha but received $actual. No installer was executed." }}
      $installArgs=@('--mode','unattended','--unattendedmodeui','none','--superpassword','{admin_pw}','--servicepassword','{admin_pw}','--serverport','{port}')
      $installProc=Start-Process -FilePath $installer -ArgumentList $installArgs -Wait -PassThru
      $installExit=$installProc.ExitCode
      Remove-Item $installer -Force -ErrorAction SilentlyContinue
      if($installExit -ne 0) {{ throw "The verified PostgreSQL installer started but failed with exit code $installExit. Review %TEMP%\\install-postgresql.log (if created) and Windows Event Viewer, then retry." }}
    }}
    Start-Sleep -Seconds 8
    $pg = @(Get-ChildItem "C:\\Program Files\\PostgreSQL\\*\\bin\\psql.exe" -ErrorAction SilentlyContinue; Get-ChildItem "C:\\Program Files (x86)\\PostgreSQL\\*\\bin\\psql.exe" -ErrorAction SilentlyContinue) | Sort-Object FullName -Descending | Select-Object -First 1
    if(-not $pg){{ throw "PostgreSQL setup returned successfully, but psql.exe could not be found under Program Files. Restart Windows and run Create Store Hub again, or install PostgreSQL 16 manually from postgresql.org." }}
  }}
  $bin=$pg.Directory.FullName
  $pgRoot=$pg.Directory.Parent.FullName
  $data=Join-Path $pgRoot 'data'
  $service=(Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1)
  if(-not $service){{ throw "The PostgreSQL Windows service could not be found." }}

  $env:PGPASSWORD='{admin_pw}'
  $psql=Join-Path $bin 'psql.exe'
  $role=(& $psql -h 127.0.0.1 -p {port} -U postgres -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='{app_user}'").Trim()
  if($LASTEXITCODE -ne 0){{ throw "Unable to authenticate to PostgreSQL as postgres. If PostgreSQL was already installed, verify the administrator password." }}
  if($role -ne '1'){{ & $psql -h 127.0.0.1 -p {port} -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE ROLE {app_user} LOGIN PASSWORD '{app_pw}';" | Out-Host }}
  else {{ & $psql -h 127.0.0.1 -p {port} -U postgres -d postgres -v ON_ERROR_STOP=1 -c "ALTER ROLE {app_user} WITH LOGIN PASSWORD '{app_pw}';" | Out-Host }}
  $exists=(& $psql -h 127.0.0.1 -p {port} -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='{db}'").Trim()
  if($exists -ne '1'){{ & (Join-Path $bin 'createdb.exe') -h 127.0.0.1 -p {port} -U postgres -O {app_user} {db} }}
  & $psql -h 127.0.0.1 -p {port} -U postgres -d postgres -v ON_ERROR_STOP=1 -c "GRANT ALL PRIVILEGES ON DATABASE {db} TO {app_user};" | Out-Host

  $conf=Join-Path $data 'postgresql.conf';$hba=Join-Path $data 'pg_hba.conf'
  if(Test-Path $conf){{
    $txt=Get-Content $conf -Raw
    if($txt -match '(?m)^#?\\s*listen_addresses\\s*='){{$txt=[regex]::Replace($txt,'(?m)^#?\\s*listen_addresses\\s*=.*$',"listen_addresses = '*'")}}else{{$txt += "`r`nlisten_addresses = '*'`r`n"}}
    if($txt -match '(?m)^#?\\s*port\\s*='){{$txt=[regex]::Replace($txt,'(?m)^#?\\s*port\\s*=.*$',"port = {port}")}}else{{$txt += "`r`nport = {port}`r`n"}}
    Set-Content -Encoding UTF8 $conf $txt
  }}
  $rule="host    {db}    {app_user}    samenet    scram-sha-256"
  if((Get-Content $hba -Raw) -notmatch [regex]::Escape($rule)){{ Add-Content $hba "`r`n# DPN Aqua Labs Store Hub - directly connected LANs only`r`n$rule`r`n" }}
  Restart-Service $service.Name -Force
  Start-Sleep -Seconds 3

  netsh advfirewall firewall delete rule name="DPN Aqua Labs Store Hub PostgreSQL" | Out-Null
  netsh advfirewall firewall add rule name="DPN Aqua Labs Store Hub PostgreSQL" dir=in action=allow protocol=TCP localport={port} profile=any remoteip=localsubnet | Out-Null

  # Do not report success until the restricted application account can actually
  # connect through PostgreSQL after the listener/HBA/firewall changes.
  $env:PGPASSWORD='{app_pw}'
  $okLocal=(& $psql -h 127.0.0.1 -p {port} -U {app_user} -d {db} -tAc "SELECT 1").Trim()
  if($LASTEXITCODE -ne 0 -or $okLocal -ne '1'){{ throw "PostgreSQL is installed, but the DPN application account cannot connect on localhost:{port}." }}
  $lan=(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {{$_.IPAddress -notlike '127.*' -and $_.AddressState -eq 'Preferred'}} | Sort-Object InterfaceMetric | Select-Object -First 1 -ExpandProperty IPAddress)
  if($lan){{
    $okLan=(& $psql -h $lan -p {port} -U {app_user} -d {db} -tAc "SELECT 1").Trim()
    if($LASTEXITCODE -ne 0 -or $okLan -ne '1'){{ throw "The Store Hub works locally but is not reachable on its LAN address ${{lan}}:{port}. Check the Windows network adapter/firewall and rerun Store Hub setup." }}
  }}

  $hubRoot=Join-Path $env:ProgramData 'DPN Aqua Labs\\Store Hub';New-Item -ItemType Directory -Force -Path $hubRoot | Out-Null
  $backupDir='{backup_dir}';New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
  $pgpass=Join-Path $hubRoot 'pgpass.conf';Set-Content -Encoding ASCII $pgpass "127.0.0.1:{port}:{db}:{app_user}:{app_pw}"
  & icacls $pgpass /inheritance:r /grant:r "SYSTEM:(R)" "${{env:USERNAME}}:(R)" | Out-Null
  $backupScript=Join-Path $hubRoot 'backup_store.ps1'
  @'
$ErrorActionPreference='Stop'
$env:PGPASSFILE='__PGPASS__'
$stamp=Get-Date -Format 'yyyyMMdd_HHmmss'
$out=Join-Path '__BACKUPDIR__' ("DPN_Aqua_Labs_$stamp.dump")
& '__PGDUMP__' -h 127.0.0.1 -p __PORT__ -U __USER__ -F c -f $out __DB__
if($LASTEXITCODE -ne 0){{throw 'pg_dump failed'}}
Get-ChildItem '__BACKUPDIR__' -Filter 'DPN_Aqua_Labs_*.dump' | Where-Object {{$_.LastWriteTime -lt (Get-Date).AddDays(-__RETENTION__)}} | Remove-Item -Force
'@.Replace('__PGPASS__',$pgpass).Replace('__BACKUPDIR__',$backupDir).Replace('__PGDUMP__',(Join-Path $bin 'pg_dump.exe')).Replace('__PORT__','{port}').Replace('__USER__','{app_user}').Replace('__DB__','{db}').Replace('__RETENTION__','{ret}') | Set-Content -Encoding UTF8 $backupScript
  $action="powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$backupScript`""
  schtasks /Create /TN "DPN Aqua Labs Store Hub Backup" /TR $action /SC DAILY /ST {backup_time} /RU SYSTEM /RL HIGHEST /F | Out-Null
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $backupScript

  Write-Result $true "Store Hub created successfully." $bin $service.Name
}} catch {{
  Write-Result $false $_.Exception.Message
  exit 1
}} finally {{ Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }}
'''
    script_path.write_text(script,encoding='utf-8')


def _copy_local_store_to_remote(opts):
    url=_remote_url('127.0.0.1',opts['port'],opts['database'],opts['username'],opts['app_password'],'prefer')
    remote=create_engine(url,future=True,pool_pre_ping=True)
    local=create_engine(f'sqlite:///{DB}',future=True)
    copied=0
    try:
        Base.metadata.create_all(remote);Base.metadata.create_all(local)
        with remote.connect() as rc:
            # Destination must be empty of business data. Tables themselves can already exist.
            existing=rc.execute(sql_text('SELECT COUNT(*) FROM employees')).scalar() or 0
        if existing:return 0,'destination_not_empty'
        # Capture any legacy local image files into ProductAsset before migration.
        try:
            LS=sessionmaker(bind=local,expire_on_commit=False)
            with LS() as ls:
                for prof in ls.query(ProductProfile).all():
                    if not getattr(prof,'image_path','') or not Path(prof.image_path).exists():continue
                    asset=ls.query(ProductAsset).filter_by(product_id=prof.product_id).first()
                    if asset and asset.image_data:continue
                    path=Path(prof.image_path);data=path.read_bytes()
                    if len(data)>12*1024*1024:continue
                    if not asset:asset=ProductAsset(product_id=prof.product_id);ls.add(asset)
                    asset.filename=path.name;asset.mime_type={'.png':'image/png','.webp':'image/webp','.bmp':'image/bmp'}.get(path.suffix.lower(),'image/jpeg');asset.image_data=data;asset.updated_at=datetime.now()
                ls.info['skip_revision']=True;ls.commit()
        except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        with local.connect() as lc,remote.begin() as rc:
            for table in Base.metadata.sorted_tables:
                rows=[dict(r) for r in lc.execute(select(table)).mappings().all()]
                if rows:rc.execute(table.insert(),rows);copied+=len(rows)
            for table in Base.metadata.sorted_tables:
                if 'id' not in table.c:continue
                try:rc.execute(sql_text(f"SELECT setval(pg_get_serial_sequence('{table.name}','id'), COALESCE((SELECT MAX(id) FROM {table.name}),1), true)"))
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
        return copied,'ok'
    finally:
        local.dispose();remote.dispose()

class HubWizard(QDialog):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.setWindowTitle('Create DPN Store Hub');fit_dialog_to_screen(self,owner,820,700,minimum_width=440,minimum_height=420)
        root=QVBoxLayout(self);root.setContentsMargins(22,20,22,20)
        title=QLabel('Create Your DPN Store Hub');title.setObjectName('v28Title');root.addWidget(title)
        sub=QLabel('Turn this computer into the central store server. DPN Aqua Labs will handle the database, LAN access, backups, migration, and workstation pairing setup for you.');sub.setWordWrap(True);sub.setObjectName('subtitle');root.addWidget(sub)
        self.tabs=QTabWidget();root.addWidget(self.tabs,1)
        self._build_identity();self._build_server();self._build_protection();self._build_finish()
        foot=QHBoxLayout();self.state=QLabel('Ready. Nothing has been changed yet.');self.state.setWordWrap(True);foot.addWidget(self.state,1);self.create=QPushButton('Create Store Hub');self.create.setObjectName('primary');self.create.clicked.connect(lambda:HubWizard.run(self));foot.addWidget(self.create);close=QPushButton('Cancel');close.clicked.connect(self.reject);foot.addWidget(close);root.addLayout(foot)
    def card(self,title,desc):
        p=QWidget();v=QVBoxLayout(p);v.setContentsMargins(10,14,10,14);h=QLabel(title);h.setObjectName('section');v.addWidget(h);d=QLabel(desc);d.setWordWrap(True);d.setObjectName('subtitle');v.addWidget(d);return p,v
    def _build_identity(self):
        p,v=self.card('1 • Store Identity','Name the store and this main computer. Other workstations will discover this identity automatically when pairing.')
        f=QFormLayout();self.facility=QLineEdit(self.owner.config.get('facility_name','DPN Aqua Labs'));f.addRow('Store name',self.facility);self.node=QLineEdit('DPN Store Hub');f.addRow('Hub workstation name',self.node);self.role=QComboBox();self.role.addItems(['Store Hub / Server','Manager Office + Hub','Owner Office + Hub']);f.addRow('Hub role',self.role);v.addLayout(f);self.tabs.addTab(p,'Store')
    def _build_server(self):
        p,v=self.card('2 • Built-in Store Hub','DPN Aqua Labs now uses its own built-in Store Hub for the standard one-click deployment. No PostgreSQL, WinGet, EnterpriseDB, Docker, database username, or database password is required.')
        ip,subnet=_lan_ip_and_subnet();info=QLabel(f'Hub LAN address detected: {ip}\nLocal subnet: {subnet}\nOther DPN Aqua Labs computers will pair automatically through Store Mesh.');info.setWordWrap(True);v.addWidget(info)
        f=QFormLayout()
        self.engine=QComboBox();self.engine.addItems(['Built-in DPN Store Hub']);self.engine.setEnabled(False);f.addRow('Store Hub engine',self.engine)
        self.port=QSpinBox();self.port.setRange(1024,65535);self.port.setValue(47822);f.addRow('Secure Store Hub port',self.port)
        v.addLayout(f)
        self.pgstate=QLabel('READY • Built-in mode keeps the store database on this computer and securely serves it to paired workstations. No external database installation or Internet download is used.');self.pgstate.setWordWrap(True);v.addWidget(self.pgstate)
        self.tabs.addTab(p,'Server')
    def _build_protection(self):
        p,v=self.card('3 • Protection & Backups','The hub is restricted to the Windows Private network / local subnet. Daily database backups are created automatically and old backups are rotated.')
        f=QFormLayout();self.backup=QLineEdit(str(Path(os.environ.get('ProgramData',str(Path.home())))/'DPN Aqua Labs'/'Store Hub'/'Backups'));f.addRow('Backup folder',self.backup);self.time=QTimeEdit();self.time.setDisplayFormat('HH:mm');self.time.setTime(__import__('PySide6.QtCore',fromlist=['QTime']).QTime(2,0));f.addRow('Daily backup time',self.time);self.ret=QSpinBox();self.ret.setRange(3,365);self.ret.setValue(30);f.addRow('Keep backups (days)',self.ret);v.addLayout(f)
        self.migrate=QCheckBox('Migrate this computer’s existing DPN Aqua Labs data into the Store Hub');self.migrate.setChecked(True);v.addWidget(self.migrate)
        note=QLabel('Security defaults: encrypted Store Hub transport, DPAPI-protected pairing key, local-subnet firewall access, database file kept only on the Hub PC, and no public Internet database exposure.');note.setWordWrap(True);note.setObjectName('subtitle');v.addWidget(note);self.tabs.addTab(p,'Protection')
    def _build_finish(self):
        p,v=self.card('4 • What happens next','After creation, restart DPN Aqua Labs. This computer becomes the Store Hub. To add another PC, open Store Network → Open Pairing, then use Find My Store on the new PC.')
        self.summary=QTextBrowser();self.summary.setPlainText('Recommended built-in mode will:\n\n• Use the existing DPN Aqua Labs database as the central store database\n• Start the encrypted DPN Store Hub service on this PC\n• Configure local-subnet firewall access\n• Keep the database on this PC only; client computers never open the file directly\n• Enable zero-touch pairing for additional workstations\n• Require no PostgreSQL installation for normal store operation');v.addWidget(self.summary);self.tabs.addTab(p,'Finish')
    def run(self):
        # v2.9.5: one-click Store Hub is intentionally built-in only.
        facility=self.facility.text().strip() or 'DPN Aqua Labs';host,_=_lan_ip_and_subnet()
        opts={'engine':'embedded','facility':facility,'host':host,'port':self.port.value(),'backup_dir':Path(self.backup.text().strip()),'backup_time':self.time.time().toString('HH:mm'),'retention_days':self.ret.value(),'node_name':self.node.text().strip() or 'DPN Store Hub','node_role':'Store Hub','migrate':False}
        msg=f'Create the built-in DPN Store Hub on this computer?\n\nStore: {facility}\nHub: {host}:{opts["port"]}\n\nNo PostgreSQL download or external database installer will be used. Your current DPN Aqua Labs data remains in place and becomes the shared store database.'
        if QMessageBox.question(self,'Create Built-in Store Hub',msg,QMessageBox.Yes|QMessageBox.No)!=QMessageBox.Yes:return
        self.create.setEnabled(False);self.state.setText('Creating built-in DPN Store Hub…');self.tabs.setEnabled(False)
        threading.Thread(target=self._worker_embedded,args=(opts,),daemon=True).start()
    def _worker_embedded(self,opts):
        try:
            from .remote_sqlite import generate_key,test_connection
            key=generate_key();cfg=load_config();cfg['facility_name']=opts['facility'];net=cfg.setdefault('network',{})
            net.update({'mode':'embedded_hub','host':'127.0.0.1','port':int(opts['port']),'database':'dpn_aqua_labs','username':'embedded','password':key,'sslmode':'none','sync_interval_ms':1200,'node_name':opts['node_name'],'node_role':'Store Hub','store_id':secrets.token_hex(8)})
            cfg['hub']={'is_hub':True,'hub_type':'built_in','created_at':datetime.now().isoformat(timespec='seconds'),'backup_dir':str(opts['backup_dir']),'backup_time':opts['backup_time'],'retention_days':opts['retention_days']};cfg['setup_complete']=True
            save_config(cfg);save_database_secret('embedded',key)
            # Add a current-user startup launcher so the Hub can run even when the POS UI is closed.
            if os.name=='nt':
                try:
                    startup=Path(os.environ.get('APPDATA',str(Path.home())))/'Microsoft'/'Windows'/'Start Menu'/'Programs'/'Startup';startup.mkdir(parents=True,exist_ok=True)
                    exe=Path(sys.executable)
                    if getattr(sys,'frozen',False):cmd=f'@echo off\r\nstart "" /min "{exe}" --hub-server\r\n'
                    else:cmd=f'@echo off\r\nstart "" /min "{exe}" "{Path(__file__).resolve().parents[1]/"launcher.py"}" --hub-server\r\n'
                    (startup/'DPN_Aqua_Labs_Store_Hub.cmd').write_text(cmd,encoding='utf-8')
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
                # Best-effort local-subnet firewall rule. Failure does not destroy the Hub config.
                try:
                    ps=f'netsh advfirewall firewall delete rule name="DPN Aqua Labs Built-in Store Hub" | Out-Null; netsh advfirewall firewall add rule name="DPN Aqua Labs Built-in Store Hub" dir=in action=allow protocol=TCP localport={int(opts["port"])} profile=any remoteip=localsubnet | Out-Null; netsh advfirewall firewall delete rule name="DPN Aqua Labs Mobile API" | Out-Null; netsh advfirewall firewall add rule name="DPN Aqua Labs Mobile API" dir=in action=allow protocol=TCP localport=47823 profile=any remoteip=localsubnet | Out-Null'
                    subprocess.run(['powershell.exe','-NoProfile','-Command',ps],timeout=30,capture_output=True,text=True)
                except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            # Start a detached Hub server now and verify it before declaring success.
            args=[sys.executable,'--hub-server'] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).resolve().parents[1]/'launcher.py'),'--hub-server']
            flags=(getattr(subprocess,'DETACHED_PROCESS',0)|getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)) if os.name=='nt' else 0
            subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags)
            ok=False;last=''
            for _ in range(20):
                time.sleep(.25)
                try:test_connection('127.0.0.1',opts['port'],key,timeout=1);ok=True;break
                except Exception as ex:last=str(ex)
            if not ok:raise RuntimeError('The built-in Store Hub was configured but did not start successfully. '+last)
            self.owner.v28_bridge.success.emit('Built-in Store Hub created and verified. Your existing store data is now the shared central database. No PostgreSQL installation was required.')
        except Exception as ex:self.owner.v28_bridge.fail.emit(str(ex))
    def _worker(self,opts):
        appdir=Path.home()/'.dpn_aqua_labs';appdir.mkdir(parents=True,exist_ok=True);token=secrets.token_hex(8);script=Path(tempfile.gettempdir())/f'dpn_store_hub_{token}.ps1';result=appdir/f'hub_setup_{token}.json'
        try:
            _make_bootstrap_script(opts,script,result)
            script_arg=str(script).replace("'", "''")
            cmd=f"$p=Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -PassThru -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','{script_arg}'); exit $p.ExitCode"
            proc=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-Command',cmd],capture_output=True,text=True,timeout=1800)
            if not result.exists():raise RuntimeError('Store Hub setup did not return a result. Administrator approval may have been cancelled.')
            data=json.loads(result.read_text(encoding='utf-8-sig'))
            if not data.get('ok'):raise RuntimeError(data.get('message') or 'Store Hub setup failed.')
            copied=0;mstatus='skipped'
            if opts['migrate']:
                copied,mstatus=_copy_local_store_to_remote(opts)
                if mstatus=='destination_not_empty':raise RuntimeError('The new Store Hub database already contains business data, so automatic migration was stopped to prevent duplicates.')
            cfg=load_config();cfg['facility_name']=opts['facility'];net=cfg.setdefault('network',{});net.update({'mode':'network','host':'127.0.0.1','port':opts['port'],'database':opts['database'],'username':opts['username'],'password':opts['app_password'],'sslmode':'prefer','sync_interval_ms':1500,'node_name':opts['node_name'],'node_role':'Store Hub','store_id':secrets.token_hex(8)});cfg['hub']={'is_hub':True,'created_at':datetime.now().isoformat(timespec='seconds'),'backup_dir':str(opts['backup_dir']),'backup_time':opts['backup_time'],'retention_days':opts['retention_days'],'postgres_service':data.get('service',''),'postgres_bin':data.get('pgbin','')};cfg['setup_complete']=True;save_config(cfg);save_database_secret(opts['username'],opts['app_password']);save_hub_admin_secret('postgres',opts['admin_password'])
            self.owner.v28_bridge.success.emit(f'Store Hub created successfully. {copied:,} existing records were migrated.' if opts['migrate'] else 'Store Hub created successfully.')
        except Exception as ex:self.owner.v28_bridge.fail.emit(str(ex))
        finally:
            try:script.unlink(missing_ok=True)
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            try:result.unlink(missing_ok=True)
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
    def done_ok(self,msg):
        self.state.setText(msg);self.create.setEnabled(True);self.tabs.setEnabled(True)
        QMessageBox.information(self,'Store Hub Ready',msg+'\n\nRestart DPN Aqua Labs now. After restart, open Store Network and use Open Pairing to connect the rest of your store computers without typing database settings.');self.accept()
    def done_fail(self,msg):
        self.state.setText('Setup stopped: '+msg);self.create.setEnabled(True);self.tabs.setEnabled(True);QMessageBox.critical(self,'Store Hub Setup Failed',msg+'\n\nNo automatic database deletion was performed. You can correct the issue and run Create Store Hub again.')

def v28_create_hub(self):
    d=HubWizard(self);self._v28_active_wizard=d;d.exec();self._v28_active_wizard=None

def network_center_v28(self):
    # Build v2.7 network center then prepend one-click first-hub onboarding.
    w=self._v28_old_page('Store Network');layout=w.layout()
    hub=self.config.get('hub',{})
    card=QFrame();card.setObjectName('v28HubHero');h=QHBoxLayout(card);h.setContentsMargins(20,18,20,18);copy=QVBoxLayout();e=QLabel('ONE-CLICK STORE HUB');e.setObjectName('eyebrow');copy.addWidget(e);t=QLabel('Create the first store server with the built-in DPN Store Hub.');t.setObjectName('v28Title');copy.addWidget(t);d=QLabel('DPN Aqua Labs keeps your existing store database on this Hub PC, securely shares it across the private store LAN, and prepares zero-touch workstation pairing without installing PostgreSQL.');d.setWordWrap(True);d.setObjectName('subtitle');copy.addWidget(d);h.addLayout(copy,1)
    b=QPushButton('Store Hub Active' if hub.get('is_hub') else 'Create DPN Store Hub');b.setObjectName('primary');b.setMinimumHeight(48);b.clicked.connect(lambda:v28_create_hub(self));h.addWidget(b)
    layout.insertWidget(1,card)
    if hub.get('is_hub'):
        stat=QFrame();stat.setObjectName('v28Success');sl=QHBoxLayout(stat);a=QLabel(f"HUB ONLINE • Backups {hub.get('backup_time','02:00')} • Retention {hub.get('retention_days',30)} days");a.setObjectName('v28Status');sl.addWidget(a);sl.addStretch();p=QPushButton('Open Backup Folder');p.clicked.connect(lambda:os.startfile(hub.get('backup_dir')) if os.name=='nt' and Path(hub.get('backup_dir','')).exists() else None);sl.addWidget(p);layout.insertWidget(2,stat)
    return w

def page_v28(self,n):
    if n=='Store Network':return network_center_v28(self)
    return self._v28_old_page(n)

def apply_modern_ui_v28(Main):
    mod=sys.modules.get(Main.__module__)
    if mod and V28_STYLE not in mod.STYLE:mod.STYLE+=V28_STYLE
    Main._v28_old_page=Main.page
    Main.page=page_v28;Main.v28_create_hub=v28_create_hub
    old_init=Main.__init__
    def init(self,*a,**kw):
        self.v28_bridge=_V28Bridge();old_init(self,*a,**kw)
        self.v28_bridge.success.connect(lambda m:self._v28_active_wizard.done_ok(m) if getattr(self,'_v28_active_wizard',None) else QMessageBox.information(self,'Store Hub',m))
        self.v28_bridge.fail.connect(lambda m:self._v28_active_wizard.done_fail(m) if getattr(self,'_v28_active_wizard',None) else QMessageBox.critical(self,'Store Hub',m))
        self._v28_active_wizard=None
    Main.__init__=init

class _V28Bridge(QObject):
    success=Signal(str);fail=Signal(str)
