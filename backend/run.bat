@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==============================
echo   StudyPilot 后端启动
echo ==============================

:: 优先项目内 venv，避免误用系统 Python
if exist ".venv\Scripts\python.exe" (
    set "PYTHON=.venv\Scripts\python.exe"
) else (
    set PYTHON=python
    where python >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] 没找到 Python，请安装 Python 3.10+ 或创建 backend\.venv
        pause
        exit /b 1
    )
)

:: 启动
echo 启动中... API 文档 http://localhost:8000/docs
echo.
%PYTHON% -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

pause
