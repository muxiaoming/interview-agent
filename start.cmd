@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not defined PORT set "PORT=8765"
if not defined UV_CACHE_DIR set "UV_CACHE_DIR=%CD%\.uv-cache"
set "OPEN_ARG=--open"
if defined NO_BROWSER set "OPEN_ARG="

rem Locate uv: PATH first, then common install locations
set "UV_CMD="
for %%P in (uv.exe) do set "UV_CMD=%%~$PATH:P"
if not defined UV_CMD if exist "%LOCALAPPDATA%\Microsoft\WindowsApps\uv.exe" set "UV_CMD=%LOCALAPPDATA%\Microsoft\WindowsApps\uv.exe"
if not defined UV_CMD if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV_CMD=%USERPROFILE%\.local\bin\uv.exe"
if not defined UV_CMD if exist "D:\WinClaw\resources\bin\uv.exe" set "UV_CMD=D:\WinClaw\resources\bin\uv.exe"

if not exist "%PY%" goto bootstrap

"%PY%" -c "import fastapi, uvicorn, pyaudiowpatch, faster_whisper" >nul 2>&1
if errorlevel 1 goto install

goto run

:bootstrap
echo.
echo ============================================
echo   First run: preparing Python environment
echo ============================================
if not defined UV_CMD goto use_python

echo [1/2] Creating .venv with uv ...
"%UV_CMD%" venv --python 3.12 .venv
if errorlevel 1 "%UV_CMD%" venv .venv
if not exist "%PY%" goto no_python
goto install

:use_python
where python >nul 2>&1
if errorlevel 1 goto no_python
echo [1/2] Creating .venv with system Python ...
python -m venv .venv
if not exist "%PY%" goto no_python

:install
echo [2/2] Installing dependencies (first run: about 5-15 minutes) ...
if not defined UV_CMD (
  "%PY%" -m pip install --upgrade pip
  "%PY%" -m pip install -r requirements.txt
) else (
  "%UV_CMD%" pip install --python "%PY%" -r requirements.txt
)
if errorlevel 1 goto install_fail

:run
echo.
echo ============================================
echo   Interview Recorder
echo ============================================
echo   Browser will open: http://127.0.0.1:%PORT%
echo   1) Device check  2) Start recording
echo   3) Stop recording  4) Verify
echo.
echo   Keep this window open. Closing it stops the server.
echo ============================================
"%PY%" cli.py serve --host 127.0.0.1 --port %PORT% %OPEN_ARG%
if errorlevel 1 pause
exit /b 0

:no_python
echo.
echo [0/2] Python/uv not found. Installing Python 3.12 ...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0bootstrap_python.ps1"
if errorlevel 1 goto python_install_failed
if exist "%PY%" goto install
goto python_install_failed

:python_install_failed
echo.
echo [x] Automatic Python setup failed.
echo     Check network/proxy, then run start.cmd again.
echo     Manual fallback (check "Add python.exe to PATH"):
echo       https://www.python.org/downloads/windows/
echo.
pause
exit /b 1

:install_fail
echo.
echo [x] Dependency install failed. Check network/proxy, then run start.cmd again.
echo     If uv reports a cache permission error, run:
echo       set UV_CACHE_DIR=%CD%\.uv-cache
echo.
pause
exit /b 1
