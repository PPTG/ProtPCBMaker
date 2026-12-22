@echo off
rem Start ProtPCBMaker in the system tray (no console window).
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m protpcb tray
