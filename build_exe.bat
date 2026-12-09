@echo off
setlocal
cd /d "%~dp0"
title StemPrep - build exe
REM Builds dist\StemPrep.exe : ONE file, runs on Windows 10/11 with NO Python installed.
REM Run this ONCE on any PC that has Python 3.10+ (python.org, tick "Add to PATH").

set PY=
where py >nul 2>nul && set PY=py
if "%PY%"=="" (where python >nul 2>nul && set PY=python)
if "%PY%"=="" (
  echo Python not found. Install Python 3.12 from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) and run again.
  pause & exit /b 1
)

%PY% -m venv .venv_build
if errorlevel 1 goto err
call .venv_build\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install numpy scipy soundfile tkinterdnd2 pyinstaller
if errorlevel 1 goto err

python tests\test_core.py
if errorlevel 1 goto err

pyinstaller --noconfirm --clean --onefile --windowed --name StemPrep --collect-all tkinterdnd2 --collect-all soundfile run_stemprep.py
if errorlevel 1 goto err

echo.
echo Self-test of the built exe...
dist\StemPrep.exe --selftest selftest.txt
type selftest.txt
echo.
echo DONE: dist\StemPrep.exe  ^(copy this single file to any Windows 10/11 PC^)
pause & exit /b 0

:err
echo.
echo BUILD FAILED - take a screenshot of this window and send it.
pause & exit /b 1
