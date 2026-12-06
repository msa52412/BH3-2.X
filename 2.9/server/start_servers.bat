@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

REM ---- Python：优先用装好依赖的 3.12，找不到就用 PATH 里的 ----
set "PY=C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"

REM ---- 首次运行：把 artifacts\ab 部署到本目录（mock29 按相对路径读 ab\）----
if not exist "ab\data\android_compressed\DataVersion.unity3d" (
  if exist "..\artifacts\ab\data\android_compressed\DataVersion.unity3d" (
    echo [deploy] 从 ..\artifacts\ab 部署 662 个下发包 ...
    xcopy /E /I /Y "..\artifacts\ab" "ab" >nul
  ) else (
    echo [ERR] 找不到 ab\ 也找不到 ..\artifacts\ab，请先放好下发包
    pause
    exit /b 1
  )
)

if not exist "users\10001.json" (
  echo [ERR] 缺 users\10001.json（账号文件）
  pause
  exit /b 1
)

echo 启动 mock29（协议服务 80/443/8899/21019）...
start "mock29" "%PY%" mock29.py
timeout /t 2 >nul

echo 启动 gm29（GM 平台 http://127.0.0.1:8900/）...
start "gm29" "%PY%" gm29.py --port 8900
timeout /t 2 >nul

start "" http://127.0.0.1:8900/
echo.
echo 两个窗口请保持打开；关闭窗口即停止对应服务。
echo 端口核对：netstat -ano | findstr ":80 :443 :8899 :21019 :8900"
pause
