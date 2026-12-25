@echo off
rem ============================================================
rem  Scheduled-task entry for job-market-insight (ASCII only,
rem  because cmd parses .bat with the legacy ANSI code page and
rem  UTF-8 Chinese comments can stall or corrupt execution).
rem  Log: logs\run_YYYYMMDD_HHMMSS.log (each step echoed)
rem ============================================================
rem Auto-detect project root directory (parent of scripts/)
pushd "%~dp0.."
set "ROOT=%CD%"
popd

rem Auto-detect python interpreter (prefer python, fallback to py -3)
where python >nul 2>&1
if not errorlevel 1 (
    set "PYTHON=python"
) else (
    set "PYTHON=py -3"
)
rem scheduled-task env has no UTF-8 hint: python children fall back to gbk
rem and crash on chars like yen-sign in salary text. Force UTF-8 IO.
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"
for /f "tokens=1-6 delims=/:. " %%a in ("%date% %time%") do set "TS=%%a%%b%%c_%%d%%e"
set "LOG=%ROOT%\logs\run_%TS%.log"

echo [%date% %time%] batch started > "%LOG%"
echo ROOT=%ROOT% >> "%LOG%"
echo PYTHON=%PYTHON% >> "%LOG%"

cd /d "%ROOT%" >> "%LOG%" 2>&1

rem Wait up to 15min for network: after wake-from-sleep, DNS/network
rem often needs 10-60s to come up; running immediately fails with
rem getaddrinfo failed. ping doubles as DNS+connectivity check.
set /a NW=0
:waitnet
ping -n 1 www.zhaopin.com >nul 2>&1
if not errorlevel 1 goto netok
set /a NW+=1
if %NW% geq 30 goto netfail
echo [%time%] waiting for network (%NW%/30) >> "%LOG%"
ping -n 31 127.0.0.1 >nul 2>&1
goto waitnet
:netfail
echo [%time%] network not ready after 15min, abort >> "%LOG%"
exit /b 99
:netok
echo [%time%] network ready >> "%LOG%"

echo [%time%] step1: run_all.py starting >> "%LOG%"
"%PYTHON%" "%ROOT%\scripts\run_all.py" >> "%LOG%" 2>&1
set "RC=%errorlevel%"
echo [%date% %time%] step1 finished, exitcode=%RC% >> "%LOG%"
exit /b %RC%
