@echo off
chcp 65001 >nul
setlocal
rem 在 ASCII 路径下编译 HAP，规避 hvigor 不支持中文工程路径的问题。
rem 用法：双击本文件，或在命令行执行 app\tools\build-hap.bat

set "APP_DIR=%~dp0.."
for %%i in ("%APP_DIR%") do set "APP_DIR=%%~fi"

if not defined DEVECO_HOME set "DEVECO_HOME=D:\DevEco Studio"
if not exist "%DEVECO_HOME%\tools\hvigor\bin\hvigorw.bat" set "DEVECO_HOME=C:\Program Files\Huawei\DevEco Studio"
if not exist "%DEVECO_HOME%\tools\hvigor\bin\hvigorw.bat" (
  echo [ERROR] 找不到 DevEco Studio，请设置 DEVECO_HOME 环境变量。
  exit /b 1
)

set "BUILD_ROOT=%PUBLIC%\StudyPilot-build"
set "BUILD_APP=%BUILD_ROOT%\app"

echo [1/4] 同步源码到 %BUILD_APP%
if exist "%BUILD_ROOT%" rmdir /s /q "%BUILD_ROOT%"
mkdir "%BUILD_ROOT%"
robocopy "%APP_DIR%" "%BUILD_APP%" /MIR /XD oh_modules build .hvigor .idea dist /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo [ERROR] 源码同步失败。
  exit /b 1
)

set "DEVECO_SDK_HOME=%DEVECO_HOME%\sdk"
set "NODE_HOME=%DEVECO_HOME%\tools\node"
set "JAVA_HOME=%DEVECO_HOME%\jbr"
set "PATH=%NODE_HOME%;%PATH%"

echo [2/4] ohpm install
pushd "%BUILD_APP%"
call "%DEVECO_HOME%\tools\ohpm\bin\ohpm.bat" install --all
if errorlevel 1 (
  echo [ERROR] ohpm install 失败。
  popd
  exit /b 1
)

echo [3/4] hvigor assembleHap
call "%DEVECO_HOME%\tools\hvigor\bin\hvigorw.bat" --mode module -p product=default assembleHap --no-daemon
if errorlevel 1 (
  echo [ERROR] 编译失败，请查看上面的 ArkTS 错误。
  popd
  exit /b 1
)

echo [4/4] 复制 HAP
if not exist "%APP_DIR%\dist" mkdir "%APP_DIR%\dist"
copy /Y "%BUILD_APP%\entry\build\default\outputs\default\entry-default-unsigned.hap" "%APP_DIR%\dist\" >nul
if errorlevel 1 (
  echo [ERROR] HAP 复制失败。
  popd
  exit /b 1
)

echo.
echo 编译成功：%APP_DIR%\dist\entry-default-unsigned.hap
echo 未签名包不能直接安装；真机请在 DevEco 配置自动签名后 Run。
popd
endlocal
