@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe scripts\doctor.py
if errorlevel 1 goto failed
.venv\Scripts\python.exe -u app.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Startup failed. See README.md for Cairo and Potrace or use Docker Desktop.
echo No OpenAI API key is required to start the local website.
pause
exit /b 1
