@echo off
chcp 65001 >nul
title OpenClaw 目录修复工具
echo ==========================================
echo     OpenClaw 目录修复工具
echo ==========================================
echo.

set "OPENCLAW_DIR=%USERPROFILE%\.openclaw"
set "JF_OPENCLAW_DIR=%USERPROFILE%\OpenClaw\JF-OpenClaw"

:: 检查 JF-OpenClaw 是否存在
if not exist "%JF_OPENCLAW_DIR%" (
    echo [错误] 未找到 JF-OpenClaw 目录！
    echo 请先运行 install.bat 下载代码，或手动下载 JF-OpenClaw 到 %USERPROFILE%\OpenClaw\
    pause
    exit /b 1
)

echo [1/4] 备份现有配置...
if exist "%OPENCLAW_DIR%\openclaw.json" (
    copy /Y "%OPENCLAW_DIR%\openclaw.json" "%TEMP%\openclaw.json.bak" >nul
    echo [✓] 已备份 openclaw.json
)
if exist "%OPENCLAW_DIR%\config.yaml" (
    copy /Y "%OPENCLAW_DIR%\config.yaml" "%TEMP%\config.yaml.bak" >nul
    echo [✓] 已备份 config.yaml
)
if exist "%OPENCLAW_DIR%\.env" (
    copy /Y "%OPENCLAW_DIR%\.env" "%TEMP%\.env.bak" >nul
    echo [✓] 已备份 .env
)

echo.
echo [2/4] 清理现有目录...
if exist "%OPENCLAW_DIR%" (
    rmdir /S /Q "%OPENCLAW_DIR%" 2>nul
    timeout /t 1 >nul
    echo [✓] 已清理旧目录
)
mkdir "%OPENCLAW_DIR%"

echo.
echo [3/4] 复制正确结构...
xcopy /E /Y /I "%JF_OPENCLAW_DIR%\*" "%OPENCLAW_DIR%\" >nul
echo [✓] 已复制文件

echo.
echo [4/4] 恢复配置...
if exist "%TEMP%\openclaw.json.bak" (
    copy /Y "%TEMP%\openclaw.json.bak" "%OPENCLAW_DIR%\openclaw.json" >nul
    echo [✓] 已恢复 openclaw.json
)
if exist "%TEMP%\config.yaml.bak" (
    copy /Y "%TEMP%\config.yaml.bak" "%OPENCLAW_DIR%\config.yaml" >nul
    echo [✓] 已恢复 config.yaml
)
if exist "%TEMP%\.env.bak" (
    copy /Y "%TEMP%\.env.bak" "%OPENCLAW_DIR%\.env" >nul
    echo [✓] 已恢复 .env
)

echo.
echo ==========================================
echo     修复完成！
echo ==========================================
echo.
echo 安装路径: %OPENCLAW_DIR%
echo.
echo 当前目录结构:
dir /B "%OPENCLAW_DIR%"
echo.
echo 按任意键启动 OpenClaw...
pause

:: 启动
cd /d "%OPENCLAW_DIR%"
start-enhanced.bat
