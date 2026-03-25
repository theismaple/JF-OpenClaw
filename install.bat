@echo off
chcp 65001 >nul
title OpenClaw 一键安装程序
echo ==========================================
echo     OpenClaw 安装程序
echo ==========================================
echo.

:: 检查管理员权限
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [错误] 请以管理员身份运行此脚本！
    echo 右键点击脚本，选择"以管理员身份运行"
    pause
    exit /b 1
)

:: 检测网络环境，自动切换国内镜像
echo [检测] 检查网络环境...
ping -n 1 -w 3000 registry.npmjs.org >nul 2>&1
if %errorLevel% neq 0 (
    echo [切换] 检测到国外源连接失败，切换到淘宝镜像...
    npm config set registry https://registry.npmmirror.com
    echo [✓] 已切换到淘宝镜像
) else (
    echo [✓] 国外源连接正常
)

:: 创建安装目录
set "INSTALL_DIR=%USERPROFILE%\OpenClaw"
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"

:: 检查当前目录是否是 JF-OpenClaw（用户直接复制的项目）
if exist "%~dp0install.bat" if exist "%~dp0start-enhanced.bat" (
    echo [检测到] 本地 JF-OpenClaw 项目，直接使用当前目录...
    set "SOURCE_DIR=%~dp0"
    cd /d "%~dp0"
) else (
    :: 否则使用 INSTALL_DIR
    cd /d "%INSTALL_DIR%"
    set "SOURCE_DIR=JF-OpenClaw"
)

echo [1/7] 检查系统环境...

:: 检查 Python
python --version >nul 2>&1
if %errorLevel% neq 0 (
    echo [安装] 未检测到 Python，正在安装 Python 3.13...
    powershell -Command "& {$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.13.2/python-3.13.2-amd64.exe' -OutFile 'python_installer.exe'}"
    start /wait python_installer.exe /quiet InstallAllUsers=0 PrependPath=1 Include_test=0
    del python_installer.exe
    echo [✓] Python 3.13 安装完成
) else (
    for /f "tokens=*" %%a in ('python --version 2^>^&1') do echo [✓] 已检测到 %%a
)

:: 检查 Node.js
node --version >nul 2>&1
if %errorLevel% neq 0 (
    echo [安装] 未检测到 Node.js，正在安装 Node.js 22 LTS...
    powershell -Command "& {$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -Uri 'https://nodejs.org/dist/v22.14.0/node-v22.14.0-x64.msi' -OutFile 'nodejs.msi'}"
    start /wait msiexec /i nodejs.msi /quiet /norestart
    del nodejs.msi
    echo [✓] Node.js 22 LTS 安装完成
) else (
    for /f "tokens=*" %%a in ('node --version') do echo [✓] 已检测到 Node.js %%a
)

:: 安装 OpenClaw
echo [2/7] 安装 OpenClaw...
call npm list -g openclaw >nul 2>&1
if %errorLevel% neq 0 (
    npm install -g openclaw
    echo [✓] OpenClaw 安装完成
) else (
    echo [✓] OpenClaw 已安装
)

:: 刷新 PATH 环境变量（确保 openclaw 命令可用）
echo [刷新] 更新环境变量...
call refreshenv.cmd 2>nul || (
    for /f "delims=" %%i in ('npm config get prefix') do set "NPM_PREFIX=%%i"
    set "PATH=%PATH%;%NPM_PREFIX%\bin"
    set "PATH=%PATH%;%APPDATA%\npm"
)
:: 验证 openclaw 是否可用
where openclaw >nul 2>&1
if %errorLevel% neq 0 (
    echo [警告] 未检测到 openclaw 命令，尝试直接指定路径...
    for /f "delims=" %%i in ('npm config get prefix') do set "OPENCLAW_PATH=%%i\bin\openclaw.cmd"
    if exist "%OPENCLAW_PATH%" (
        set "OPENCLAW_CMD=%OPENCLAW_PATH%"
    ) else (
        set "OPENCLAW_CMD=openclaw"
    )
) else (
    set "OPENCLAW_CMD=openclaw"
)
echo [✓] 环境变量已更新

:: 安装 Claude Code（修正包名）
echo [3/7] 安装 Claude Code...
where claude >nul 2>&1
if %errorLevel% neq 0 (
    npm install -g claude-code
    echo [✓] Claude Code 安装完成
) else (
    echo [✓] Claude Code 已安装
)

:: 安装 Python 依赖
echo [4/7] 安装 Python 依赖...
python -m pip install --upgrade pip -q
python -m pip install fastapi uvicorn httpx pyyaml pydantic psutil requests -q
echo [✓] Python 依赖安装完成

:: 下载 JF-OpenClaw 代码（仅当没有本地源码时）
echo [5/7] 检查 JF-OpenClaw 代码...
if "%SOURCE_DIR%"=="JF-OpenClaw" (
    if not exist "JF-OpenClaw" (
        echo [下载] 正在从 GitHub 下载 JF-OpenClaw...
        git clone https://github.com/theismaple/JF-OpenClaw.git JF-OpenClaw 2>nul
        if errorLevel 1 (
            echo [提示] 未检测到 Git，将使用备用下载方式...
            powershell -Command "& {$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -Uri 'https://github.com/theismaple/JF-OpenClaw/archive/refs/heads/main.zip' -OutFile 'jf-openclaw.zip'; Expand-Archive -Path 'jf-openclaw.zip' -DestinationPath '.' -Force; Rename-Item -Path 'JF-OpenClaw-main' -NewName 'JF-OpenClaw'}"
            del jf-openclaw.zip 2>nul
        )
    )
) else (
    echo [✓] 使用本地 JF-OpenClaw 项目
)
echo [✓] JF-OpenClaw 代码准备完成

:: 复制到 .openclaw 目录
echo [6/7] 复制到 .openclaw 目录...
if not exist "%USERPROFILE%\.openclaw" mkdir "%USERPROFILE%\.openclaw"
xcopy /E /Y /I "%SOURCE_DIR%\*" "%USERPROFILE%\.openclaw\" >nul
echo [✓] 复制完成

:: 初始化 OpenClaw 配置
echo [7/7] 初始化 OpenClaw 配置...
%OPENCLAW_CMD% config set gateway.mode local
%OPENCLAW_CMD% config set gateway.auth.token "admin123"
echo [✓] 网关配置完成（密码: admin123）
echo.
echo [提示] 系统已内置免费模型，开箱即用。
echo       如需配置 DeepSeek 或其他模型，请运行 openclaw config set 命令。

cd /d "%USERPROFILE%\.openclaw"

echo.
echo ==========================================
echo     安装完成！
echo ==========================================
echo.
echo 默认配置：
echo   - 网关密码: admin123
echo   - 内置模型: MiniMax-M2.7 (新用户赠送7天)
echo   - 控制面板: http://localhost:18790
echo.
echo 如需配置其他模型(DeepSeek/GPT-4等)：
echo   openclaw config set models.providers.xxx.apiKey "你的Key"
echo.
echo [Claude Code 认证提示]
echo   Claude Code 已安装，但需要手动登录认证：
echo   1. 在终端运行: claude
echo   2. 按提示打开浏览器完成 Anthropic 账号登录
echo   3. 完成授权后即可使用 Claude Code
echo.
echo   如暂时不需要，可跳过此步骤（OpenClaw 仍可正常使用）
echo   后续随时可运行 claude 命令完成认证
echo.
echo 正在启动 OpenClaw...
echo.

:: 启动 OpenClaw 网关（在新窗口）
start "OpenClaw Gateway" cmd /k "%OPENCLAW_CMD% gateway"

timeout /t 3 >nul

:: 启动增强版管理器
start-enhanced.bat
