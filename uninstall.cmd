@echo off
setlocal

set "SCRIPT_DIR=%~dp0"

echo [CosmosSkills] Start uninstall...
rem Prefer pwsh: junction target inspection works natively via LinkTarget.
set "PS=pwsh"
where pwsh >nul 2>nul || set "PS=powershell"
%PS% -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%scripts\uninstall.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
  echo.
  echo [CosmosSkills] Uninstall failed. ExitCode=%EXIT_CODE%
  echo Please run again in terminal for details:
  echo powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%scripts\uninstall.ps1" -DryRun
  pause
  exit /b %EXIT_CODE%
)

echo.
pause
exit /b 0
