@echo off
cd /d "%~dp0"
if "%~1"=="" (
    echo.
    echo   Drag a screenshot PNG file onto this icon.
    echo   Or run: start.bat crop shots\xxx.png --batch
    echo.
    pause
    exit /b 1
)
call start.bat crop "%~1" --batch
