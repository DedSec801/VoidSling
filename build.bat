@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

rem --- normalize current directory without trailing backslash (prevents \" quote escaping in Windows) ---
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
cd /d "%ROOT%"
title VOID SLING v0.1.0 build

set "MAIN_PY=%ROOT%\main.py"
set "DIST_DIR=%ROOT%\dist"
if not exist "%MAIN_PY%" goto no_game

rem --- find installed Python (3.14 down to 3.10, then default) ---
set "PY="
for %%V in (3.14 3.13 3.12 3.11 3.10) do call :try_py "py -%%V"
call :try_py "py -3"
call :try_py "python"
if not defined PY goto no_python
echo Using Python: %PY%

set "TEMP_BASE=%TEMP%"
if "%TEMP_BASE:~-1%"=="\" set "TEMP_BASE=%TEMP_BASE:~0,-1%"
set "WORK=%TEMP_BASE%\voidsling_build_%RANDOM%%RANDOM%"
set "VENV_DIR=%WORK%\venv"
set "BUILD_DIR=%WORK%\build"
set "VPY=%VENV_DIR%\Scripts\python.exe"

echo [1/4] Creating temporary environment...
%PY% -m venv "%VENV_DIR%"
if errorlevel 1 goto failed
if not exist "%VPY%" goto failed

echo [2/4] Installing pygame and pyinstaller (internet required)...
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install --only-binary=:all: pygame-ce
if errorlevel 1 "%VPY%" -m pip install --only-binary=:all: pygame
if errorlevel 1 "%VPY%" -m pip install pygame-ce
if errorlevel 1 goto failed
"%VPY%" -m pip install pyinstaller
if errorlevel 1 goto failed

echo [3/4] Building VoidSling.exe (modular v0.1.0)...
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --windowed --name "VoidSling" --paths "%ROOT%" --hidden-import "config" --hidden-import "utils" --hidden-import "storage" --hidden-import "audio" --hidden-import "entities" --hidden-import "world" --hidden-import "renderer" --hidden-import "updater" --hidden-import "ui" --hidden-import "urllib.request" --hidden-import "urllib.error" --hidden-import "ssl" --distpath "%DIST_DIR%" --workpath "%BUILD_DIR%" --specpath "%WORK%" "%MAIN_PY%"
if errorlevel 1 goto failed
if not exist "%DIST_DIR%\VoidSling.exe" goto failed

echo [4/4] Removing temporary files...
rmdir /s /q "%WORK%"

echo.
echo DONE: "%DIST_DIR%\VoidSling.exe"
pause
exit /b 0

:try_py
if defined PY exit /b 0
for /f "delims=" %%O in ('%~1 -c "import sys, venv; print('OK' if sys.version_info >= (3, 10) else 'NO')" 2^>nul') do (
    if "%%O"=="OK" set "PY=%~1"
)
exit /b 0

:no_game
echo ERROR: main.py not found. Put build.bat next to main.py and the game modules.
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
