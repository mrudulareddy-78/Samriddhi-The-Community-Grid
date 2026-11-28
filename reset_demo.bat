@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" ( echo Please run setup.bat first. & pause & exit /b 1 )
echo This deletes data\samriddhi.db and data\uploads and recreates the demo dataset.
choice /M "Continue"
if errorlevel 2 exit /b 0
".venv\Scripts\python.exe" run.py --reset
pause
