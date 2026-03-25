# 见枫 OpenClaw 一键增强安装版 (Windows)

为 OpenClaw 添加企业级进程守护和 Web 管理面板。


## 功能特性

| 特性 | 说明 |
|------|------|
| 进程守护 | Gateway 崩溃时自动重启 |
| 健康检查 | HTTP 无响应时自动恢复 |
| Web 面板 | 可视化管理和监控 |
| 自动清理 | 启动前清理残留进程 |
| 防死循环 | 重启次数限制保护 |

## 快速开始

### 方法一：一键安装（推荐）

1. **下载本仓库**到本地
2. **右键 `install.bat` → 以管理员身份运行**
3. 等待自动安装 Python 3.13、Node.js 22 LTS、Claude Code 和 OpenClaw
   - 脚本会自动检测国内/国外网络环境，切换最佳镜像源
   - 如已安装 Python/Node.js/OpenClaw/Claude Code，会自动跳过
4. 安装完成后按提示完成 Claude Code 认证（可选）
5. 浏览器自动打开配置面板 http://localhost:18790

### 方法二：手动安装

**1. 复制到用户目录**

```batch
xcopy /E /I "JF-OpenClaw" "%USERPROFILE%\.openclaw"
```

**2. 安装依赖并启动**

```batch
cd "%USERPROFILE%\.openclaw"
pip install -r openclaw/requirements.txt
start-enhanced.bat
```

浏览器自动打开 http://localhost:18790

### 方法三：Claude Code 认证（可选）

Claude Code 已随 install.bat 自动安装，但需要**手动完成 Anthropic 账号认证**才能使用：

```batch
claude
```

按提示打开浏览器完成登录授权。如暂时不需要，可跳过此步骤（OpenClaw 仍可正常使用）。

## 日常使用

| 操作 | 命令 |
|------|------|
| **启动** | `start-enhanced.bat` |
| **停止** | `stop-enhanced.bat` |
| **Claude 认证** | `claude`（首次使用需要）|

断网或重启后，直接运行启动脚本即可恢复所有服务。

## 使用说明

### Web 控制面板

访问 http://localhost:18790

| 按钮 | 功能 |
|------|------|
| ▶️ 启动 | 手动启动 Gateway |
| 🔄 重启 | 重启 Gateway（配置更新后使用） |
| ⏹️ 停止 | 停止 Gateway（30秒内不会自动重启） |
| 📄 查看日志 | 查看 Gateway 运行日志 |

## 项目结构

```
JF-OpenClaw/
├── install.bat              # Windows 一键安装（智能检测+国内镜像）
├── start-enhanced.bat       # Windows 一键启动
├── stop-enhanced.bat        # Windows 一键停止
├── openclaw/
│   ├── core/
│   │   ├── openclaw-watchdog.py    # 进程守护
│   │   ├── openclaw-dashboard.py   # Web 控制面板
│   │   └── watchdog.py             # 守护进程
│   └── requirements.txt
└── README.md
```

## 配置其他模型（可选）

本安装包已配置 **OpenClaw 官方赠送模型**（MiniMax-M2.7，新用户赠送7天免费额度），开箱即用。

如需添加其他模型（DeepSeek、GPT-4、文心等），请在安装完成后编辑配置文件：

```batch
notepad "%USERPROFILE%\.openclaw\openclaw.json"
```

按 OpenClaw 官方文档添加模型 provider 配置，格式示例：

```json
{
  "models": {
    "providers": {
      "deepseek": {
        "baseUrl": "https://api.deepseek.com/v1",
        "apiKey": "sk-你的Key",
        "models": [...]
      }
    }
  }
}
```

或使用命令行配置：
```batch
openclaw config set models.providers.xxx.baseUrl "..."
openclaw config set models.providers.xxx.apiKey "..."
```

配置完成后重启 Gateway：
```batch
openclaw gateway stop
openclaw gateway
```

### Claude Code 认证（可选）

Claude Code 已自动安装，但需要手动完成 Anthropic 账号认证：

```batch
claude
```

按提示打开浏览器完成登录授权。如暂时不需要，可跳过此步骤，后续随时可运行 `claude` 命令完成认证。

**注意**：Claude Code 需要 Anthropic 账号和 Claude Pro 订阅才能使用。

### 查看当前配置
```batch
type "%USERPROFILE%\.openclaw\openclaw.json"
```

配置完成后重启 Gateway：
```batch
openclaw gateway stop
openclaw gateway
```

## 故障排查

### 安装过程中组件已存在

install.bat 会自动检测以下组件，如已安装则跳过：
- **Python 3.13** - 通过 `python --version` 检测
- **Node.js 22 LTS** - 通过 `node --version` 检测
- **OpenClaw** - 通过 `npm list -g openclaw` 检测
- **Claude Code** - 通过 `where claude` 检测

如需强制重新安装某组件，可先手动卸载后再运行 install.bat。

### 网络连接失败

install.bat 会自动检测 npm 官方源连接情况：
- 国外源可用：使用默认 npm 源
- 国外源不可用：自动切换到淘宝镜像

如需手动切换：
```batch
npm config set registry https://registry.npmmirror.com
```

### Dashboard 无法访问

```batch
netstat -ano | findstr 18790
```

### Gateway 启动失败

查看 Watchdog 日志获取详细错误：

```batch
type "%USERPROFILE%\.openclaw\watchdog.log"
```

### 端口占用

如果 18789 或 18790 端口被占用，先关闭占用进程：

```batch
taskkill /F /IM node.exe 2>nul
taskkill /F /IM python.exe 2>nul
```

## 日志文件位置

- **Watchdog 日志**: `%USERPROFILE%\.openclaw\watchdog.log`
- **Gateway 日志**: `%USERPROFILE%\.openclaw\gateway.log`

## 微信：isymf715 订阅号：isjianfeng  服务号：jianfengbot

## 许可证

MIT License
