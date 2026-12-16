@echo off
REM Runs hush. as admin so the system-wide (hosts file) site block works too.
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
REM hush.exe: Python's window runner with hush's own name and icon, so Task Manager and docks show hush., not Python
for /f "delims=" %%i in ('%PY% core\launcher.py') do set PYW=%%i
powershell -NoProfile -Command "Start-Process -FilePath '%PYW%' -ArgumentList '\"%~dp0app.py\"' -WorkingDirectory '%~dp0' -Verb RunAs"
