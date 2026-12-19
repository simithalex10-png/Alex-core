@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (start "ALEX CORE Server" /min py servidor.py) else (start "ALEX CORE Server" /min python servidor.py)
timeout /t 2 /nobreak >nul
start "" http://127.0.0.1:8765
