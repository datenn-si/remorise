@echo off
setlocal
cd /d %~dp0

rem Keep the downloaded Python and the uv cache inside this folder,
rem so deleting the folder removes everything this launcher fetched.
set "UV_CACHE_DIR=%~dp0.uv\cache"
set "UV_PYTHON_INSTALL_DIR=%~dp0.uv\python"

if not exist uv.exe echo [start] E101: uv.exe not found. Extract the whole archive again.
if not exist uv.exe pause
if not exist uv.exe exit /b 1

set "ENV_CREATED="
if not exist backend\.env set "ENV_CREATED=1"
if not exist backend\.env copy backend\.env.example backend\.env >nul
if not exist backend\.env echo [start] E103: Failed to create backend\.env.
if not exist backend\.env pause
if not exist backend\.env exit /b 1
if defined ENV_CREATED echo [start] Created backend\.env. Edit it to set LLM_BASE_URL and LLM_MODEL, then run start.bat again.
if defined ENV_CREATED pause
if defined ENV_CREATED exit /b 0

set "NEED_INSTALL="
if not exist backend\.venv\Scripts\python.exe set "NEED_INSTALL=1"
if defined NEED_INSTALL echo [start] First run: downloading Python and installing dependencies...
if defined NEED_INSTALL pushd backend
if defined NEED_INSTALL ..\uv.exe sync --frozen --no-dev
if defined NEED_INSTALL if errorlevel 1 popd
if defined NEED_INSTALL if errorlevel 1 echo [start] E102: Failed to install Python and dependencies. Check the network connection and run start.bat again.
if defined NEED_INSTALL if errorlevel 1 pause
if defined NEED_INSTALL if errorlevel 1 exit /b 1
if defined NEED_INSTALL popd

backend\.venv\Scripts\python.exe prod.py %*
if errorlevel 1 pause
endlocal
