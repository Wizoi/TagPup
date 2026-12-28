@echo off
REM setup.bat
REM Wrapper to run setup.ps1 in PowerShell bypass mode
setlocal
powershell -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
set "SETUP_EXIT=%errorlevel%"
pause
exit /b %SETUP_EXIT%
