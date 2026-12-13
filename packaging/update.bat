@echo off
setlocal
cd /d "%~dp0"
set "ARCHIVE="
for %%F in (remorise-*.zip) do set "ARCHIVE=%%F"
if not defined ARCHIVE (
  echo Update archive not found.
  echo Download it from the launcher and place it in this folder.
  pause
  exit /b 1
)
set "TMPDIR=%TEMP%\remorise-update-%RANDOM%"
mkdir "%TMPDIR%"
powershell -NoProfile -Command "Expand-Archive -LiteralPath '%ARCHIVE%' -DestinationPath '%TMPDIR%' -Force"
if errorlevel 1 (
  echo Failed to extract the archive.
  pause
  exit /b 1
)
set "NEWNAME="
for /d %%D in ("%TMPDIR%\Remorise\remorise-*") do set "NEWNAME=%%~nxD"
if not defined NEWNAME (
  echo Unexpected archive contents.
  pause
  exit /b 1
)
if exist "%NEWNAME%" (
  echo %NEWNAME% already exists.
  pause
  exit /b 1
)
set "OLDENV="
for /d %%D in (remorise-*) do if exist "%%D\backend\.env" set "OLDENV=%%D\backend\.env"
move "%TMPDIR%\Remorise\%NEWNAME%" "%NEWNAME%" >nul
if defined OLDENV copy /y "%OLDENV%" "%NEWNAME%\backend\.env" >nul
for /d %%D in (remorise-*) do if /i not "%%D"=="%NEWNAME%" rmdir /s /q "%%D"
copy /y "%TMPDIR%\Remorise\update.bat" "update.bat.new" >nul 2>&1
del "%ARCHIVE%"
rmdir /s /q "%TMPDIR%"
echo Update complete. Start the launcher in %NEWNAME%.
if exist "update.bat.new" move /y "update.bat.new" "update.bat" >nul
pause
