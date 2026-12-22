@echo off
rem Build dist\ProtPCBMaker\ProtPCBMaker.exe with PyInstaller.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m pip install -q pyinstaller || exit /b 1
".venv\Scripts\python.exe" packaging\make_icon.py packaging\protpcb.ico || exit /b 1
".venv\Scripts\pyinstaller.exe" packaging\protpcb.spec --noconfirm --clean || exit /b 1
echo.
echo Built: dist\ProtPCBMaker\ProtPCBMaker.exe
