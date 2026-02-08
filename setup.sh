#!/bin/bash
# Pic2TeX 管理脚本
# 用法:
#   ./setup.sh install   - 安装依赖
#   ./setup.sh run       - 启动应用
#   ./setup.sh build     - 打包为 macOS .app
#   ./setup.sh dmg       - 创建 DMG 安装包
#   ./setup.sh clean     - 清理构建产物
#   ./setup.sh           - 显示帮助

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

APP_NAME="Pic2TeX"
DMG_NAME="Pic2TeX-Installer"

# ── 通用函数 ──────────────────────────────────────────────

check_python() {
    if ! command -v python3 &>/dev/null; then
        echo "❌ 未找到 python3，请先安装 Python 3。"
        echo "   推荐: brew install python3"
        exit 1
    fi
    echo "✅ $(python3 --version)"
}

ensure_venv() {
    if [ -d "venv" ]; then
        echo "✅ 虚拟环境已存在。"
    else
        echo "⏳ 创建虚拟环境..."
        python3 -m venv venv
        echo "✅ 虚拟环境创建完成。"
    fi
    source venv/bin/activate
}

# ── install: 安装依赖 ────────────────────────────────────

do_install() {
    echo "=========================================="
    echo "  Pic2TeX - 安装依赖"
    echo "=========================================="
    echo ""

    check_python
    ensure_venv

    echo "⏳ 升级 pip..."
    pip install --upgrade pip -q

    echo "⏳ 安装依赖（pyobjc 编译可能需要几分钟）..."
    pip install -r requirements.txt

    echo ""
    echo "=========================================="
    echo "  ✅ 安装完成！"
    echo "=========================================="
    echo ""
    echo "启动方式："
    echo "  ./setup.sh run"
    echo ""
}

# ── run: 启动应用 ─────────────────────────────────────────

do_run() {
    if [ ! -d "venv" ]; then
        echo "❌ 未找到虚拟环境，请先安装依赖："
        echo "   ./setup.sh install"
        exit 1
    fi

    source venv/bin/activate
    python pic2tex.py
}

# ── build: 打包 .app ─────────────────────────────────────

do_build() {
    echo "=========================================="
    echo "  Pic2TeX - 打包 macOS 应用"
    echo "=========================================="
    echo ""

    check_python
    ensure_venv

    echo "⏳ 升级 pip..."
    pip install --upgrade pip -q

    echo "⏳ 安装依赖..."
    pip install -r requirements.txt -q
    pip install py2app -q

    echo "⏳ 清理旧的构建..."
    rm -rf build dist .eggs

    echo "⏳ 正在打包（可能需要几分钟）..."
    python setup_app.py py2app 2>&1 | tail -5

    # py2app 有时使用小写文件名
    if [ -d "dist/pic2tex.app" ] && [ ! -d "dist/${APP_NAME}.app" ]; then
        mv "dist/pic2tex.app" "dist/${APP_NAME}.app"
    fi

    if [ -d "dist/${APP_NAME}.app" ]; then
        APP_SIZE=$(du -sh "dist/${APP_NAME}.app" | cut -f1)
        echo ""
        echo "=========================================="
        echo "  ✅ 打包成功！"
        echo "=========================================="
        echo ""
        echo "应用位置: dist/${APP_NAME}.app"
        echo "应用大小: $APP_SIZE"
        echo ""
        echo "使用方式："
        echo "  1. 双击 dist/${APP_NAME}.app 启动"
        echo "  2. 或拖拽到 /Applications 目录安装"
        echo "  3. 或命令行: open dist/${APP_NAME}.app"
        echo ""
        echo "创建 DMG 安装包："
        echo "  ./setup.sh dmg"
        echo ""
    else
        echo ""
        echo "❌ 打包失败，请检查上方错误信息。"
        exit 1
    fi
}

# ── dmg: 创建 DMG 安装包 ─────────────────────────────────

do_dmg() {
    if [ ! -d "dist/${APP_NAME}.app" ]; then
        echo "❌ 未找到 dist/${APP_NAME}.app，请先打包："
        echo "   ./setup.sh build"
        exit 1
    fi

    echo "=========================================="
    echo "  Pic2TeX - 创建 DMG 安装包"
    echo "=========================================="
    echo ""

    echo "⏳ 创建 DMG 安装包..."

    rm -f "dist/${DMG_NAME}.dmg"

    STAGING="dist/dmg_staging"
    rm -rf "$STAGING"
    mkdir -p "$STAGING"

    cp -R "dist/${APP_NAME}.app" "$STAGING/"
    ln -s /Applications "$STAGING/Applications"

    hdiutil create -volname "$APP_NAME" \
        -srcfolder "$STAGING" \
        -ov -format UDZO \
        "dist/${DMG_NAME}.dmg"

    rm -rf "$STAGING"

    DMG_SIZE=$(du -sh "dist/${DMG_NAME}.dmg" | cut -f1)
    echo ""
    echo "=========================================="
    echo "  ✅ DMG 创建成功！"
    echo "=========================================="
    echo ""
    echo "文件: dist/${DMG_NAME}.dmg"
    echo "大小: $DMG_SIZE"
    echo ""
    echo "分发方式: 将 DMG 文件发送给用户，双击打开后"
    echo "拖拽 ${APP_NAME}.app 到 Applications 文件夹即可安装。"
    echo ""
}

# ── clean: 清理构建产物 ──────────────────────────────────

do_clean() {
    echo "⏳ 清理构建产物..."
    rm -rf build dist .eggs __pycache__ *.egg-info
    echo "✅ 清理完成。"
}

# ── 帮助信息 ──────────────────────────────────────────────

show_help() {
    echo "=========================================="
    echo "  Pic2TeX 管理脚本"
    echo "=========================================="
    echo ""
    echo "用法: ./setup.sh <命令>"
    echo ""
    echo "命令："
    echo "  install   安装依赖（创建虚拟环境 + pip install）"
    echo "  run       启动应用（开发模式）"
    echo "  build     打包为独立 macOS .app 应用"
    echo "  dmg       创建 DMG 安装包（需先 build）"
    echo "  clean     清理构建产物（build/dist 等）"
    echo ""
    echo "示例："
    echo "  ./setup.sh install          # 首次使用，安装依赖"
    echo "  ./setup.sh run              # 开发模式启动"
    echo "  ./setup.sh build            # 打包 .app"
    echo "  ./setup.sh build && ./setup.sh dmg  # 打包并创建 DMG"
    echo ""
}

# ── 入口 ──────────────────────────────────────────────────

case "${1:-help}" in
    install)  do_install ;;
    run)      do_run ;;
    build)    do_build ;;
    dmg)      do_dmg ;;
    clean)    do_clean ;;
    help|*)   show_help ;;
esac
