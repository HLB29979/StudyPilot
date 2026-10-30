@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==============================
echo   StudyPilot + ngrok 启动
echo ==============================
echo.

:: 找 Python
where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] 没找到 Python
    pause
    exit /b 1
)

:: 1. 启动 FastAPI
echo [1/2] 启动 StudyPilot 后端...
start "StudyPilot" cmd /c "python -m uvicorn main:app --host 0.0.0.0 --port 8000"
timeout /t 3 /nobreak >nul

:: 2. 启动 ngrok
echo [2/2] 启动 ngrok 公网映射...
start "ngrok" cmd /c "%USERPROFILE%\AppData\Local\ngrok\ngrok.exe http 8000"

echo.
echo ==============================
echo   启动完成！
echo.
echo   本地地址： http://localhost:8000/api/upload
echo   ngrok 地址：请查看弹出的 ngrok 窗口
echo   找到 "Forwarding" 行
echo   把 https://xxx.ngrok-free.dev/api/upload 发到群里！
echo ==============================
echo.
echo 按任意键关闭本窗口（服务仍在后台运行）
pause >nul
