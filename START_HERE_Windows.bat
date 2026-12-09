@echo off
setlocal
cd /d "%~dp0"
title StemPrep launcher

REM 1) find Python (py launcher or python)
set PY=
where py >nul 2>nul && set PY=py
if "%PY%"=="" (where python >nul 2>nul && set PY=python)
if "%PY%"=="" (
  echo Python is not installed.
  echo Install Python 3.10+ from https://www.python.org/downloads/
  echo IMPORTANT: tick "Add python.exe to PATH" during setup, then run this file again.
  pause
  exit /b 1
)

REM 2) install libraries once
if not exist ".deps_ok" (
  echo Installing libraries (first run only, needs internet)...
  %PY% -m pip install --upgrade pip
  %PY% -m pip install numpy scipy soundfile tkinterdnd2
  if errorlevel 1 (
    echo.
    echo Library installation failed. Take a screenshot of this window and send it.
    pause
    exit /b 1
  )
  echo ok> .deps_ok
)

REM 3) run
%PY% run_stemprep.py
if errorlevel 1 pause
