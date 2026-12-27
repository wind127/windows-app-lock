@echo off
setlocal DisableDelayedExpansion
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
set "check="
if not "%~2"=="" goto usage
if /i "%~1"=="--check" set "check=-Check"
if /i "%~1"=="-Check" set "check=-Check"
if not "%~1"=="" if not defined check goto usage
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0deploy.ps1" %check%
set "result=%errorlevel%"
if not "%result%"=="0" if not defined check (
    echo Exit code: %result%
    pause
)
exit /b %result%

:usage
echo Usage: Deploy.cmd [--check]
exit /b 1
