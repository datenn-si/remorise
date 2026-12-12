@echo off
setlocal
cd /d %~dp0

set "UV="
if exist "%~dp0uv.exe" set "UV=%~dp0uv.exe"
if not defined UV if exist "%~dp0tools\uv.exe" set "UV=%~dp0tools\uv.exe"
if not defined UV (
  where uv >nul 2>nul
  if not errorlevel 1 set "UV=uv"
)
if not defined UV (
  echo [launcher] uv not found. Install uv from https://docs.astral.sh/uv/ and run this script again.
  pause
  exit /b 1
)

cd launcher
"%UV%" run python -m remorise_launcher %*
if errorlevel 1 pause
endlocal
