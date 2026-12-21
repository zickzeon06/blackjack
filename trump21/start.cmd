@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -Command "try { if ((Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:5173/).Content.Contains('TRUMP 21')) { exit 0 } } catch {} exit 1"
if not errorlevel 1 (
  start "" "http://127.0.0.1:5173/"
  exit /b 0
)
if not exist node_modules\vite\bin\vite.js (
  call npm ci
  if errorlevel 1 goto fail
)
call npm run dev -- --open
if not errorlevel 1 exit /b 0
:fail
echo Unable to start TRUMP 21. Check Node.js and port 5173.
pause
exit /b 1
