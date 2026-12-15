@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  python -m venv .venv
) else (
  py -3 -m venv .venv
)
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe -X utf8 builder\build.py %*
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Build failed. Check Python, input folders and the messages above.
pause
exit /b 1
