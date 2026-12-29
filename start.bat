@echo off
cd /d "%~dp0"
for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env") do set "%%a=%%b"
py -m pip install -U discord.py
py ai_room.py
pause