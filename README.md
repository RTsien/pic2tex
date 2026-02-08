# Pic2TeX

Mac 截图转 LaTeX 工具。通过快捷键截屏，调用大模型 Vision API 将图片中的数学公式/文本转换为精确的 LaTeX 格式。

支持所有 OpenAI 兼容 API：
- **本地 LM Studio**（推荐 Qwen2.5-VL）
- **远程 Qwen**（通义千问 VL 系列）
- **OpenAI**（GPT-4o）
- 其他兼容接口

## 功能

- 🔑 全局快捷键截屏（默认 `Ctrl+Shift+5`）
- 📷 macOS 原生区域截屏
- 🤖 调用 Vision 大模型识别公式/文本
- 📋 一键复制 LaTeX 到剪贴板
- ⚙️ GUI 设置界面，支持动态切换 API
- 🖥️ 状态栏常驻，轻量运行
- 📦 支持打包为独立 `.app` 应用，双击即用

## 快速开始

### 方式一：直接运行（开发模式）

```bash
git clone <repo-url>
cd pic2tex

# 安装依赖
./setup.sh install

# 启动
./setup.sh run
```

### 方式二：打包为独立 App

打包后无需安装 Python 或任何依赖，双击即可运行。

```bash
# 打包 .app
./setup.sh build

# 启动
open dist/Pic2TeX.app
# 或拖拽到 /Applications 目录安装
```

### 方式三：创建 DMG 安装包（用于分发）

```bash
./setup.sh build
./setup.sh dmg
# 生成 dist/Pic2TeX-Installer.dmg
```

## setup.sh 命令参考

| 命令 | 说明 |
|---|---|
| `./setup.sh install` | 创建虚拟环境并安装依赖 |
| `./setup.sh run` | 开发模式启动应用 |
| `./setup.sh build` | 打包为独立 macOS `.app` |
| `./setup.sh dmg` | 创建 DMG 安装包（需先 build） |
| `./setup.sh clean` | 清理构建产物 |
| `./setup.sh` | 显示帮助信息 |

## 配置

编辑 `config.yaml`（打包后位于 `~/Library/Application Support/Pic2TeX/config.yaml`）：

```yaml
api:
  # LM Studio 本地
  base_url: http://localhost:1234/v1
  api_key: lm-studio
  model: qwen2.5-vl-7b-instruct

  # 远程 Qwen
  # base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
  # api_key: sk-your-key
  # model: qwen-vl-max

  # OpenAI
  # base_url: https://api.openai.com/v1
  # api_key: sk-your-key
  # model: gpt-4o

shortcut:
  key: "5"
  modifiers:
    - ctrl
    - shift
```

也可以启动后通过状态栏菜单「设置」修改 API 地址、密钥和模型。

## 使用

1. 启动后状态栏出现 **𝑓(𝑥)** 图标
2. 按 **Ctrl+Shift+5**（或自定义快捷键）触发截屏
3. 框选需要识别的区域
4. 等待 API 返回结果（状态栏显示 ⏳）
5. 结果窗口弹出，展示 LaTeX 代码
6. 点击「复制 LaTeX」按钮复制到剪贴板

## 权限

首次运行需要授予以下 macOS 权限：

- **辅助功能**：用于监听全局快捷键（系统设置 > 隐私与安全 > 辅助功能）
- **屏幕录制**：用于截屏功能（系统设置 > 隐私与安全 > 屏幕录制）

## 项目结构

```
pic2tex/
├── pic2tex.py       # 主程序
├── config.yaml      # API 和快捷键配置
├── setup.sh         # 管理脚本（安装/运行/打包/DMG）
├── setup_app.py     # py2app 打包配置
├── requirements.txt # Python 依赖
└── README.md
```

## 许可证

MIT
