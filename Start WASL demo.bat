@echo off
rem Opens the WASL demo in the browser. Works without internet. Close this window to stop it.
cd /d "%~dp0"
set PY=py
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
start "" http://127.0.0.1:8765/
%PY% -m http.server 8765 --bind 127.0.0.1 -d web
pause
