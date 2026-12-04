@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The local Python environment is missing. See fingerspelling-asset-generator\README.md.
  if not "%FAG_STARTUP_PROBE%"=="1" pause
  exit /b 1
)
set "PYTHONPATH=%~dp0src;%~dp0fingerspelling-asset-generator\src;%~dp0schema3.0viewer\src"
".venv\Scripts\python.exe" -m fingerspelling_asset_generator
set "DEMO_EXIT=%errorlevel%"
if not "%DEMO_EXIT%"=="0" if not "%FAG_STARTUP_PROBE%"=="1" pause
exit /b %DEMO_EXIT%
