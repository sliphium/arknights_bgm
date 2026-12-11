@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

rem ==========================================================
rem  1. locate a Python 3.10 - 3.14
rem ==========================================================
set "PY="

py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3.12"
if defined PY goto :py_ok

py -3.11 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3.11"
if defined PY goto :py_ok

py -3.13 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3.13"
if defined PY goto :py_ok

py -3.10 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3.10"
if defined PY goto :py_ok

python -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :py_ok

echo [ERROR] Python 3.10+ not found. Install from:
echo         https://www.python.org/downloads/
echo         Remember to tick "Add python.exe to PATH".
pause
exit /b 1

:py_ok
if exist ".venv\Scripts\python.exe" goto :venv_ready

%PY% -c "import sys; sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,14) else 1)" >nul 2>&1
if errorlevel 1 goto :bad_python

echo [1/2] creating .venv ...
%PY% -m venv .venv
if errorlevel 1 goto :err

:venv_ready
set "VPY=.venv\Scripts\python.exe"

rem ==========================================================
rem  2. dependencies
rem ==========================================================
"%VPY%" -c "import cv2, pygame, mss, numpy, mutagen, rapidocr_onnxruntime" >nul 2>&1
if not errorlevel 1 goto :deps_ready

echo [2/2] installing dependencies, first run may take 2-5 minutes ...
"%VPY%" -m pip install -q --disable-pip-version-check -i https://mirrors.aliyun.com/pypi/simple/ --trusted-host mirrors.aliyun.com -r requirements.txt
if not errorlevel 1 goto :deps_ready

echo [info] aliyun mirror failed, retry with default index ...
"%VPY%" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :err

:deps_ready

rem ==========================================================
rem  3. sub commands
rem ==========================================================
if /i "%~1"=="snap" ( "%VPY%" -m app.tools.snap & goto :done )
if /i "%~1"=="crop" ( "%VPY%" -m app.tools.crop %2 %3 %4 %5 %6 %7 %8 %9 & goto :done )
if /i "%~1"=="scan" ( "%VPY%" -m app.tools.scan_test %2 %3 %4 %5 %6 %7 %8 %9 & goto :done )
if /i "%~1"=="list" ( "%VPY%" -m app.tools.enemy_list %2 %3 %4 %5 %6 %7 %8 %9 & goto :done )
if /i "%~1"=="match" ( "%VPY%" -m app.tools.match %2 %3 %4 %5 %6 %7 %8 %9 & goto :done )
if /i "%~1"=="scaffold" ( "%VPY%" -m app.tools.scaffold %2 %3 %4 %5 %6 %7 %8 %9 & goto :done )
if /i "%~1"=="audio" ( "%VPY%" -m app.tools.make_audio & goto :done )
if /i "%~1"=="audit" ( "%VPY%" -m app.tools.audit & goto :done )
if /i "%~1"=="check" ( "%VPY%" -m app.cli check & goto :done )
if /i "%~1"=="selftest" ( "%VPY%" -m app.tools.selftest & goto :done )
if /i "%~1"=="debug" ( "%VPY%" -m app.cli run --debug & goto :done )

rem ==========================================================
rem  4. default: self check + run
rem ==========================================================
if not "%~1"=="" goto :passthrough

"%VPY%" -m app.cli check
echo.
"%VPY%" -m app.cli run
if errorlevel 1 goto :err
goto :done

:passthrough
"%VPY%" -m app.cli %*
if errorlevel 1 goto :err

:done
pause
exit /b 0

:bad_python
echo [ERROR] Python 3.10 - 3.14 required. Current version:
%PY% -V
echo         Install Python 3.10 - 3.14 from https://www.python.org/downloads/
pause
exit /b 1

:err
echo.
echo [ERROR] see messages above, send me a screenshot.
pause
exit /b 1
