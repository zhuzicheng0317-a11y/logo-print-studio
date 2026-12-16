@echo off
setlocal
cd /d "%~dp0..\workstation"
if not exist "app.py" (echo Extract the entire ZIP before running.& pause & exit /b 1)
if not defined LOGO_NATIVE_BIN set "LOGO_NATIVE_BIN=C:\msys64\ucrt64\bin"
if not exist "%LOGO_NATIVE_BIN%\libcairo-2.dll" (
 echo First install MSYS2 UCRT64 Cairo and Potrace. See Windows\README.txt.
 goto failed
)
if not exist ".venv\Scripts\python.exe" (
 py -3.12 -m venv .venv
 if errorlevel 1 goto failed
)
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe -u scripts\launch_local.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. See Windows\README.txt. No API key is needed to start.
pause
exit /b 1
