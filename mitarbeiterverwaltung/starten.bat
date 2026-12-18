@echo off
rem Startet das Programm ohne .exe (Python 3.10+ erforderlich)
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
start "" pythonw start.py
