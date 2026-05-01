@echo off
setlocal

:: ============================================================
:: S.T.A.S.I.S. — LAUNCHER
:: Run this every time you want to start STASIS.
:: ============================================================

title S.T.A.S.I.S.

set "STASIS_ROOT=%~dp0"
set "STASIS_ROOT=%STASIS_ROOT:~0,-1%"
set "VENV_PYTHON=%STASIS_ROOT%\venv\Scripts\python.exe"
set "LAUNCHER=%STASIS_ROOT%\launcher\launcher.py"

:: Check install has been run
if not exist "%VENV_PYTHON%" (
    echo.
    echo  S.T.A.S.I.S. is not installed yet.
    echo  Please run INSTALL.bat first.
    echo.
    pause
    exit /b 1
)

:: Run the smart launcher (health checks + auto-repair + app start)
"%VENV_PYTHON%" "%LAUNCHER%" "%STASIS_ROOT%"

exit /b 0
