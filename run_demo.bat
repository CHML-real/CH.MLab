@echo off
rem CH.MLab demo: the real UI with a fake ComfyUI (no GPU, no models). Clips are colour placeholders.
setlocal
cd /d "%~dp0"
if not exist .venv ( python -m venv .venv || goto :nopython )
call .venv\Scripts\activate.bat
python -m pip install -q -r requirements.txt || goto :err
start "CH.MLab fake ComfyUI" /min python tests\mock_comfy.py --port 8189 --demo
set CHMLAB_CONFIG=%~dp0config.demo.json
timeout /t 2 >nul
start "" http://127.0.0.1:7860
python -m app.main
goto :eof
:nopython
echo Python 3.10+ is required. Install it from python.org and tick "Add python.exe to PATH".
pause
goto :eof
:err
echo Installing requirements failed.
pause
