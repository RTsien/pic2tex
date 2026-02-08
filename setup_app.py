"""
py2app 打包配置
使用方法: python setup_app.py py2app
"""

from setuptools import setup

APP = ["pic2tex.py"]
DATA_FILES = ["config.yaml"]

OPTIONS = {
    "argv_emulation": False,
    "iconfile": "icon.icns",  # 可选，不存在则忽略
    "plist": {
        "CFBundleName": "Pic2TeX",
        "CFBundleDisplayName": "Pic2TeX",
        "CFBundleIdentifier": "com.pic2tex.app",
        "CFBundleVersion": "1.0.0",
        "CFBundleShortVersionString": "1.0",
        "LSMinimumSystemVersion": "12.0",
        "LSUIElement": True,  # 状态栏应用，不在 Dock 显示
        "NSAppleEventsUsageDescription": "Pic2TeX 需要此权限以正常运行。",
        "NSScreenCaptureUsageDescription": "Pic2TeX 需要屏幕录制权限以截取屏幕内容。",
    },
    "packages": [
        "openai",
        "httpx",
        "httpcore",
        "anyio",
        "pydantic",
        "pydantic_core",
        "certifi",
        "yaml",
        "PIL",
    ],
    "includes": [
        "objc",
        "AppKit",
        "Foundation",
        "Quartz",
        "PyObjCTools",
        "PyObjCTools.AppHelper",
        "jiter",
        "sniffio",
        "distro",
        "tqdm",
        "typing_extensions",
        "typing_inspection",
        "annotated_types",
        "idna",
        "h11",
        "exceptiongroup",
        "shutil",
    ],
    "excludes": [
        "tkinter",
        "unittest",
        "pydoc",
        "doctest",
    ],
}

# 如果 icon.icns 不存在，移除该选项
import os

if not os.path.exists("icon.icns"):
    del OPTIONS["iconfile"]

setup(
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
