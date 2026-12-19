@echo off
cd /d "%~dp0"
title Panel SparkX i7
where py >nul 2>&1 && (start "" http://localhost:8765 & py server.py) || (start "" http://localhost:8765 & python server.py)
pause
