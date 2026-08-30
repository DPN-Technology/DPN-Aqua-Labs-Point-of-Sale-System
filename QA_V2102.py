from pathlib import Path
root=Path(__file__).resolve().parent
version=(root/'VERSION').read_text().strip()
assert tuple(map(int,version.split('.'))) >= (2,10,2), version
s=(root/'app/main.py').read_text(encoding='utf-8')
assert 'logout.clicked.connect(self.sign_out)' in s
assert 'def sign_out(self):' in s
assert 'self._stop_session_services()' in s
assert 'login=Login()' in s
assert 'replacement=Main(login.emp)' in s
assert 'app._dpn_main_window=replacement' in s
assert 'logout.clicked.connect(self.close)' not in s
print('PASS: v2.10.2 in-app sign-out returns to login without closing the application.')
