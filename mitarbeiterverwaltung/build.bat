@echo off
rem Baut Mitarbeiterverwaltung.exe (benoetigt Python 3.10+ von python.org, "Add to PATH" aktiviert)
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller || goto :fehler
python -m PyInstaller --noconfirm --onedir --windowed --noupx --name Mitarbeiterverwaltung start.py || goto :fehler
echo.
echo Fertig: dist\Mitarbeiterverwaltung\Mitarbeiterverwaltung.exe
pause
exit /b 0
:fehler
echo Fehler beim Bauen.
pause
exit /b 1
