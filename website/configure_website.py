from pathlib import Path
import sys,secrets,getpass
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
HERE=Path(__file__).resolve().parent

def q(prompt,default=''):
    v=input(f'{prompt}' + (f' [{default}]' if default else '') + ': ').strip();return v or default

def main():
    print('\nDPN Aqua Labs Website Server Setup\n')
    use_pos=False;mode='';n={}
    try:
        from app.config import load
        from app.secrets import load_database_secret
        c=load();n=c.get('network',{});sec=load_database_secret();mode=n.get('mode','local')
        if mode in {'network','embedded_hub','embedded_client'} and sec.get('password'):
            print(f'Detected DPN Aqua Labs Store Network mode: {mode}.')
            use_pos=q('Use the same live POS/Store Hub data engine?','Y').lower().startswith('y')
    except Exception as exc:
        print(f"Could not inspect the local POS configuration ({exc}); continuing with manual website setup.")
    db_url=''
    if not use_pos:
        print('\nFor a website server on a different machine, either pair that machine to the DPN Store Hub first, or provide an advanced SQLAlchemy database URL.')
        db_url=q('Advanced DPN_DATABASE_URL (leave blank to use local POS configuration)','')
    web_port=q('Website HTTP port','8088');admin=getpass.getpass('Website admin password (leave blank to generate): ') or secrets.token_urlsafe(14);secret=secrets.token_urlsafe(48)
    vals=[]
    if db_url:vals.append(f'DPN_DATABASE_URL={db_url}')
    vals += [f'DPN_WEB_HOST=0.0.0.0',f'DPN_WEB_PORT={web_port}',f'DPN_WEB_ADMIN_PASSWORD={admin}',f'DPN_WEB_SECRET={secret}',f'DPN_COOKIE_HTTPS=0']
    (HERE/'.env').write_text('\n'.join(vals)+'\n',encoding='utf-8')
    print('\nConfiguration saved to website/.env')
    if use_pos:print('Website data source: live DPN POS / Store Hub engine (no separate inventory database).')
    print(f'Admin password: {admin}')
    print('Store this password securely. Run start_website.bat next.\n')
if __name__=='__main__':main()
