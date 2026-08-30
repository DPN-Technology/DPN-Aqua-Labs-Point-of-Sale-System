# Windows Build Troubleshooting

## Error: Python was not found / Microsoft Store message

This means Windows is using the Microsoft Store **App Execution Alias** for `python.exe`, rather than a real Python installation.

The updated `build_windows.bat` no longer relies on `where python` alone. It checks:

1. `py.exe` (the official Python launcher)
2. `python.exe`
3. Common per-user Python installation folders
4. Common machine-wide Python installation folders
5. WinGet, if available

If no Python installation is found, the build script can offer to install Python 3.12 through WinGet.

### Manual installation

Install Python from:

https://www.python.org/downloads/windows/

During installation, enable **Add python.exe to PATH** and install the **Python Launcher**.

After installation, close the command window and run `build_windows.bat` again.

## Microsoft Store App Execution Alias

If Windows still intercepts `python`, open:

**Settings → Apps → Advanced app settings → App execution aliases**

Turn off the aliases for `python.exe` and `python3.exe` if they point to the Microsoft Store.

The build script can still use `py.exe`, so this setting normally does not need to be changed when the Python launcher is installed.

## Protected build console and diagnostic log

`build_windows.bat` now starts its release build inside a protected `CMD /K` host.
This means a double-clicked build window remains open even when a build step fails.
The build also streams Python, pip, QA, PyInstaller, runtime-smoke-test, and Inno Setup
output to `BUILD_LOGS\last_build.log`. The previous log is retained as
`BUILD_LOGS\previous_build.log`.

If the build fails, the last 80 log lines are printed automatically. Do not delete
the temporary build root shown in the failure message until the error has been
reviewed. A successful build still places the distributable files in `RELEASE`.
