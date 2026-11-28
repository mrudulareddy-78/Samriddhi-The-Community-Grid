@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" ( echo Please run setup.bat first. & pause & exit /b 1 )
echo Installing PyTorch (CPU) + Transformers. This downloads several hundred MB.
".venv\Scripts\python.exe" -m pip install -r requirements-ai.txt
if errorlevel 1 ( echo [ERROR] Installation failed. & pause & exit /b 1 )
echo Downloading and testing the CLIP model (about 600 MB, first time only) ...
".venv\Scripts\python.exe" scripts\download_clip.py
pause
