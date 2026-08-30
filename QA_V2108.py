from pathlib import Path
import sqlite3, tempfile, time

root=Path(__file__).resolve().parent
ver=(root/'VERSION').read_text(encoding='utf-8').strip()
assert tuple(map(int,ver.split('.')[:3])) >= (2,10,8), ver

remote=(root/'app'/'remote_sqlite.py').read_text(encoding='utf-8')
presence=(root/'app'/'presence.py').read_text(encoding='utf-8')
overlay=(root/'app'/'modern_ui_v2108.py').read_text(encoding='utf-8')
main=(root/'app'/'main.py').read_text(encoding='utf-8')
launcher=(root/'launcher.py').read_text(encoding='utf-8')
v26=(root/'app'/'modern_ui_v26.py').read_text(encoding='utf-8')

# One active terminal controller only.
assert 'apply_modern_ui_v2108(Main)' in main
assert 'apply_modern_ui_v2107(Main)' not in main
assert 'apply_modern_ui_v2105(Main)' not in main
assert 'apply_modern_ui_v2103(Main)' not in main
assert 'from app.modern_ui_v2108 import dispatch_application_commands' in launcher

# Terminal Command Center must be visible and editable.
for token in [
    'Terminal Command Center', 'Store Terminal Fleet', 'Edit Selected Terminal',
    'SAVE TERMINAL SETTINGS', 'v2108_edit_name', 'v2108_edit_type',
    'v2108_save_terminal_identity', 'Remote Lock', 'Force Sign Out',
    'Remote Command Audit', 'Store Mesh Pairing', 'Terminal Command Center")',
]:
    assert token in overlay, token
assert 'btn.setText("Terminal Command Center")' in overlay

# Stable rows: never order live terminals by age/last heartbeat.
refresh=overlay[overlay.index('def v2108_refresh_command_center'):overlay.index('def v2108_selected_node_id')]
assert '_v2108_terminal_order' in refresh
assert 'old_order + new_ids' in refresh
assert 'x["age"]' not in refresh
assert 'setSortingEnabled(False)' in refresh
assert 'setUpdatesEnabled(False)' in refresh

# Legacy duplicate System Setup terminal table and its repaint timer are gone.
setup=v26[v26.index('def system_setup_v26'):v26.index('def v26_sync_tick')]
assert 'Connected Store Terminals' not in setup
assert 'self.v26_nodes=' not in v26
assert 'v26_presence_timer' not in v26
assert 'Open Terminal Command Center' in setup

# Command broker + presence remain application-level and encrypted.
for token in [
    'queue_terminal_command','ack_terminal_command','list_terminal_commands',
    'forget_terminal','state.commands','command_history','commands": pending',
    'self.client_address[0]',
]:
    assert token in remote, token
for token in [
    'signed_in_since_epoch','latency_ms','locked_since_epoch','locked_by',
    'pop_presence_commands','ack_presence_command','terminal_disabled',
]:
    assert token in presence, token

# Real encrypted Hub runtime: two alternating heartbeats must keep deterministic
# list order, then command queue/delivery/ack must still work.
from app.remote_sqlite import (
    generate_key, start_server_thread, test_connection, send_terminal_heartbeat,
    queue_terminal_command, ack_terminal_command, list_terminal_commands,
    get_terminal_presence, forget_terminal,
)
with tempfile.TemporaryDirectory() as d:
    db=Path(d)/'qa_hub.db'; sqlite3.connect(db).close(); key=generate_key(); port=48994
    start_server_thread(db,key,'127.0.0.1',port)
    ping=test_connection('127.0.0.1',port,key,timeout=2)
    assert ping.get('protocol') >= 3 and ping.get('terminal_commands') is True, ping
    a={'node_id':'QA-A','node_name':'Front Register','node_role':'Register','computer_name':'PC-A','app_version':ver,'last_user':'Alice','state':'ACTIVE','locked':False,'disabled':False,'active':True}
    b={'node_id':'QA-B','node_name':'Back Register','node_role':'Register','computer_name':'PC-B','app_version':ver,'last_user':'Bob','state':'ACTIVE','locked':False,'disabled':False,'active':True}
    # Send in one order, then reverse heartbeat freshness several times.
    send_terminal_heartbeat('127.0.0.1',port,key,a,timeout=2)
    send_terminal_heartbeat('127.0.0.1',port,key,b,timeout=2)
    order1=[x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,2)['terminals']]
    for _ in range(3):
        send_terminal_heartbeat('127.0.0.1',port,key,b,timeout=2)
        time.sleep(0.01)
        send_terminal_heartbeat('127.0.0.1',port,key,a,timeout=2)
    order2=[x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,2)['terminals']]
    assert order1 == order2 == ['QA-B','QA-A'], (order1, order2)  # Back alphabetically before Front.

    q=queue_terminal_command('127.0.0.1',port,key,'QA-A','SET_IDENTITY',{'node_name':'Front Register 1','node_role':'Register'},'QA Lead','Sales Lead',300,2)
    cid=q['command']['command_id']
    delivered=send_terminal_heartbeat('127.0.0.1',port,key,a,timeout=2)
    assert any(c.get('command_id')==cid and c.get('action')=='SET_IDENTITY' for c in delivered.get('commands',[])), delivered
    ack=ack_terminal_command('127.0.0.1',port,key,'QA-A',cid,'COMPLETED','identity updated',2)
    assert ack.get('acknowledged') is True, ack
    history=list_terminal_commands('127.0.0.1',port,key,2)['commands']
    assert any(c.get('command_id')==cid and c.get('status')=='COMPLETED' for c in history), history
    forget_terminal('127.0.0.1',port,key,'QA-A',2)
    forget_terminal('127.0.0.1',port,key,'QA-B',2)

print('PASS: v2.10.8 visible Terminal Command Center, stable non-leapfrogging rows, editable terminal identity, consolidated presence and encrypted remote controls.')
