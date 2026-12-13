@echo off
setlocal
cd /d "%~dp0"
title VOID SLING build

if not exist "game.py" goto no_game

rem --- find Python (3.10-3.13 preferred, newer also works) ---
set "PY="
for %%V in (3.13 3.12 3.11 3.10) do call :try_py "py -%%V"
call :try_py "py -3"
call :try_py "python"
if not defined PY goto no_python
echo Using Python: %PY%

set "WORK=%TEMP%\voidsling_build_%RANDOM%%RANDOM%"
set "VPY=%WORK%\venv\Scripts\python.exe"

echo [1/4] Creating temporary environment...
%PY% -m venv "%WORK%\venv"
if errorlevel 1 goto failed

echo [2/4] Installing pygame and pyinstaller (internet required)...
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install --only-binary=:all: pygame
if errorlevel 1 "%VPY%" -m pip install --only-binary=:all: pygame-ce
if errorlevel 1 goto failed
"%VPY%" -m pip install pyinstaller
if errorlevel 1 goto failed

echo [3/4] Building VoidSling.exe...
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --windowed --name VoidSling --distpath "%~dp0dist" --workpath "%WORK%\build" --specpath "%WORK%" "%~dp0game.py"
if errorlevel 1 goto failed
if not exist "%~dp0dist\VoidSling.exe" goto failed

echo [4/4] Removing temporary files...
rmdir /s /q "%WORK%"

echo.
echo DONE: "%~dp0dist\VoidSling.exe"
pause
exit /b 0

:try_py
if defined PY exit /b 0
%~1 -c "import sys, venv; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=%~1"
exit /b 0

:no_game
echo ERROR: game.py not found. Put build.bat next to game.py.
echo If you opened it from a ZIP archive, extract the archive first.
pause
exit /b 1

:no_python
echo ERROR: Python 3.10 or newer was not found.
echo Install it from https://www.python.org/downloads/ and enable "Add python.exe to PATH".
pause
exit /b 1

:failed
echo.
echo BUILD FAILED. See the messages above.
if defined WORK if exist "%WORK%" rmdir /s /q "%WORK%"
pause
exit /b 1
