@echo off
setlocal
cd /d "%~dp0"
echo.
echo  ===  SAMRIDDHI - THE COMMUNITY GRID : one-time setup  ===
echo.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo [ERROR] Python was not found.
  echo Install Python 3.10 or newer from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause & exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
  echo [ERROR] Python 3.10+ is required. Found:
  %PY% --version
  pause & exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment in .venv ...
  %PY% -m venv .venv
  if errorlevel 1 ( echo [ERROR] Could not create the virtual environment. & pause & exit /b 1 )
)
echo Installing dependencies (Flask, Pillow) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 ( echo [ERROR] pip install failed - check your internet connection. & pause & exit /b 1 )
if not exist ".env" copy ".env.example" ".env" >nul
echo.
echo  Setup complete.  Double-click run.bat to start Samriddhi.
echo  Optional: install_ai.bat for real CLIP image classification.
echo.
pause
