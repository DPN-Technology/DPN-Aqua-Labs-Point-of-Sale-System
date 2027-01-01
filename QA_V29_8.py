from pathlib import Path

root = Path(__file__).resolve().parent
bat = (root / "build_windows.bat").read_text(encoding="utf-8", errors="replace")
version = (root / "VERSION").read_text(encoding="utf-8").strip()

assert tuple(map(int,version.split("."))) >= (2,9,8), f"Expected 2.9.8+, got {version!r}"
import re
assert re.search(r'set "BUILDROOT=%TEMP%\\DPNAL\d+"', bat), "short build root missing"
assert 'set "VENV=%BUILDROOT%\\venv"' in bat, "venv is not under short build root"
assert 'set "PYIWORK=%BUILDROOT%\\pyiwork"' in bat, "PyInstaller work path is not short"
assert 'set "PYISPEC=%BUILDROOT%\\spec"' in bat, "PyInstaller spec path is not short"
assert 'set "DIST=%BUILDROOT%\\dist"' in bat, "dist path is not short"
assert 'set "TEMP=%BUILDROOT%\\tmp"' in bat, "pip temporary extraction path is not short"
assert 'set "VENV=%CD%\\.build_env"' not in bat, "long project-local venv path returned"
assert 'set "PROJECT_ROOT=%CD%"' in bat, "absolute project root variable missing"
assert 'set "APP_LOGO=%PROJECT_ROOT%\\assets\\dpn_aqua_labs_logo.png"' in bat, "logo path variable missing"
assert 'set "APP_ICON=%PROJECT_ROOT%\\assets\\dpn_aqua_labs.ico"' in bat, "icon path variable missing"
assert 'if not exist "%CD%\\assets\\dpn_aqua_labs_logo.png" (' not in bat, "parenthesized asset check may break downloaded paths containing parentheses"
assert 'QA_V29_8.py' in bat, "v2.9.8 QA is not wired into build"
print("PASS: v2.9.8 Windows short-path/PySide6 build regression checks.")
