@echo off
rem Official entry point for the current integrated Demo (source launch).
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\demo_d01\launch.ps1"
if errorlevel 1 pause
