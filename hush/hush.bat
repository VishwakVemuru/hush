@echo off
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% -c "import webview, psutil, pystray, PIL" >nul 2>nul
if errorlevel 1 (
  echo First run: installing what hush. needs...
  %PY% -m pip install --upgrade -r requirements.txt
  if errorlevel 1 ( echo. & echo Install failed. Make sure Python 3.10+ is installed from python.org. & pause & exit /b 1 )
)
REM hush.exe: Python's window runner with hush's own name and icon, so Task Manager and docks show hush., not Python
for /f "delims=" %%i in ('%PY% core\launcher.py') do set PYW=%%i
start "" "%PYW%" "%~dp0app.py"
