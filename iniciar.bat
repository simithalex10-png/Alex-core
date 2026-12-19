@echo off
cd /d "%~dp0"
start "" http://127.0.0.1:8765
where py >nul 2>nul
if %errorlevel%==0 (py servidor.py) else (python servidor.py)
pause
