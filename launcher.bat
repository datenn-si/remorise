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

rem With the bundled uv (the downloadable distribution), keep the
rem downloaded Python and the uv cache inside this folder, so
rem deleting the folder removes everything fetched for it.
if exist "%~dp0uv.exe" set "UV_CACHE_DIR=%~dp0.uv\cache"
if exist "%~dp0uv.exe" set "UV_PYTHON_INSTALL_DIR=%~dp0.uv\python"

rem The server runs from the backend venv; prepare it on first run
rem so the launcher can start the server right away.
if not exist backend\.venv\Scripts\python.exe echo [launcher] First run: downloading Python and installing dependencies...
if not exist backend\.venv\Scripts\python.exe pushd backend
if not exist backend\.venv\Scripts\python.exe "%UV%" sync --frozen --no-dev
if not exist backend\.venv\Scripts\python.exe popd
if not exist backend\.venv\Scripts\python.exe echo [launcher] Failed to install Python and dependencies. Check the network connection and run this script again.
if not exist backend\.venv\Scripts\python.exe pause
if not exist backend\.venv\Scripts\python.exe exit /b 1

cd launcher
"%UV%" run python -m remorise_launcher %*
if errorlevel 1 pause
endlocal
