@echo off
cd /d "%~dp0"
echo.
echo   PF Mod Suite editor  ^-^>  http://localhost:1337
echo   Program logs appear below. Close this window to stop the server.
echo.
python -m uvicorn web.server:app --port 1337
echo.
echo   Server stopped.
pause
