DPN AQUA LABS v2.11.6 - WINDOWS BUILD
======================================

Run:
  build_windows.bat

IMPORTANT BUILD BEHAVIOR
------------------------
The builder now launches inside a protected CMD /K console. The console will
remain open after the batch completes or fails, so a build error cannot simply
flash and disappear.

Live build output is also saved to:
  BUILD_LOGS\last_build.log

The prior run is retained as:
  BUILD_LOGS\previous_build.log

If a step fails, the last 80 lines of the log are printed automatically.

SUCCESSFUL OUTPUT
-----------------
Portable program:
  RELEASE\DPN Aqua Labs\DPN Aqua Labs.exe

Installer (when Inno Setup 6 is installed):
  RELEASE\DPN_Aqua_Labs_Setup_v2.11.6.exe

The release builder requires CPython 3.12 x64. If it is not installed and
WinGet is available, the builder can install it for the current user.
