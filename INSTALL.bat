@echo off
setlocal enabledelayedexpansion

:: ============================================================
:: S.T.A.S.I.S. — INSTALLER BOOTSTRAP
:: Double-click this file. That's it.
:: ============================================================

title S.T.A.S.I.S. Installer

:: Get the directory this .bat file lives in
set "STASIS_ROOT=%~dp0"
set "STASIS_ROOT=%STASIS_ROOT:~0,-1%"
set "VENV_DIR=%STASIS_ROOT%\venv"
set "INSTALLER_SCRIPT=%STASIS_ROOT%\installer\installer_gui.py"

echo.
echo  ================================================
echo   S.T.A.S.I.S. — Initializing Install Sequence
echo  ================================================
echo.

:: ── Step 1: Verify Python ────────────────────────────────────
echo [1/4] Checking Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo  ERROR: Python not found in PATH.
    echo  Download Python 3.10+ from https://python.org
    echo  Make sure "Add to PATH" is checked during install.
    echo.
    pause
    exit /b 1
)

:: Check Python version is 3.10+
for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo  Found Python %PYVER%

:: ── Step 2: Create virtual environment if it doesn't exist ───
echo [2/4] Setting up virtual environment...
if not exist "%VENV_DIR%" (
    echo  Creating venv...
    python -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo  ERROR: Failed to create virtual environment.
        pause
        exit /b 1
    )
    echo  venv created.
) else (
    echo  venv already exists, skipping.
)

:: ── Step 3: Install tkinter-compatible deps for the GUI installer ─
echo [3/4] Bootstrapping installer dependencies...
"%VENV_DIR%\Scripts\pip.exe" install --quiet --upgrade pip
"%VENV_DIR%\Scripts\pip.exe" install --quiet requests ttkbootstrap

:: ── Step 4: Launch the GUI installer ─────────────────────────
echo [4/4] Launching installer GUI...
echo.

"%VENV_DIR%\Scripts\python.exe" "%INSTALLER_SCRIPT%" "%STASIS_ROOT%"

:: If installer exited with error
if errorlevel 1 (
    echo.
    echo  Installation did not complete. Check the log above.
    pause
    exit /b 1
)

echo.
echo  Installation complete. Use LAUNCH.bat to start S.T.A.S.I.S.
exit /b 0
