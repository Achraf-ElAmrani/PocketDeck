@echo off
cd /d "%~dp0"
py -m pip install -q "pycaw>=20260927" || python -m pip install -q "pycaw>=20260927"
py server.py || python server.py
pause
