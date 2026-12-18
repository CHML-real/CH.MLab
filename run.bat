@echo off
setlocal
cd /d "%~dp0"
if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv || goto :nopython
)
call .venv\Scripts\activate.bat
python -m pip install -q -r requirements.txt || goto :err
if not exist config.json copy config.example.json config.json >nul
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
