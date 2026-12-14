@echo off
REM ======================================================================
REM  amenaExim - Windows build script
REM  Builds:  dist\amenaExim\amenaExim.exe   (folder version, recommended)
REM           dist\amenaExim_single\amenaExim.exe (single-file version)
REM           dist\amenaExim.zip              (ready-to-share ZIP)
REM  Needs Python 3.10+ from python.org on the BUILD computer only.
REM  The finished application does NOT need Python.
REM ======================================================================
setlocal
cd /d "%~dp0"

where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.12 from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during installation, then run build.bat again.
  pause
  exit /b 1
)

echo [1/6] Creating build environment...
if not exist .venv (
  %PY% -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat || goto :fail

echo [2/6] Installing libraries...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || goto :fail

echo [3/6] Running automated tests...
python -m unittest discover tests || goto :fail

echo [4/6] Building folder version (onedir)...
python -m PyInstaller --noconfirm --clean --windowed --name amenaExim ^
  --icon assets\amenaExim.ico --add-data "assets;assets" --add-data "mobile;mobile" --collect-data customtkinter ^
  --version-file packaging\version_info.txt --exclude-module numpy --exclude-module pytest ^
  --paths src src\main.py || goto :fail
copy /y docs\README.txt dist\amenaExim\README.txt >nul
copy /y docs\README_Phone_Setup.txt dist\amenaExim\README_Phone_Setup.txt >nul

echo [5/6] Building single-file version (onefile)...
python -m PyInstaller --noconfirm --clean --windowed --onefile --name amenaExim ^
  --icon assets\amenaExim.ico --add-data "assets;assets" --add-data "mobile;mobile" --collect-data customtkinter ^
  --version-file packaging\version_info.txt --exclude-module numpy --exclude-module pytest ^
  --distpath dist\amenaExim_single --workpath build\onefile ^
  --paths src src\main.py || goto :fail

echo [6/6] Creating dist\amenaExim.zip ...
if exist dist\amenaExim.zip del dist\amenaExim.zip
powershell -NoProfile -Command "Compress-Archive -Path 'dist\amenaExim' -DestinationPath 'dist\amenaExim.zip'" || goto :fail

echo.
echo Build complete.
echo   Folder version : dist\amenaExim\amenaExim.exe
echo   Single file    : dist\amenaExim_single\amenaExim.exe
echo   ZIP to share   : dist\amenaExim.zip
pause
exit /b 0

:fail
echo.
echo BUILD FAILED - see the messages above.
pause
exit /b 1
