#!/usr/bin/env python3
"""
Pic2TeX - Mac 截图转 LaTeX 工具
通过快捷键截屏，调用 OpenAI 兼容 API 识别数学公式，输出 TeX 格式内容。
支持远程 Qwen / 本地 LM Studio 等 OpenAI 兼容接口。
"""

from __future__ import annotations

import base64
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
from typing import Optional

import objc
import yaml
from openai import OpenAI
from PIL import Image

# ── macOS 原生框架 ──────────────────────────────────────────────
import AppKit
import Quartz
from Foundation import NSObject, NSTimer, NSRunLoop, NSDefaultRunLoopMode
from AppKit import (
    NSApplication,
    NSApp,
    NSWindow,
    NSView,
    NSTextField,
    NSTextView,
    NSScrollView,
    NSButton,
    NSFont,
    NSColor,
    NSImage,
    NSImageView,
    NSStatusBar,
    NSMenu,
    NSMenuItem,
    NSAlert,
    NSPasteboard,
    NSStringPboardType,
    NSBezierPath,
    NSMakeRect,
    NSScreen,
    NSWindowStyleMaskTitled,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskResizable,
    NSWindowStyleMaskMiniaturizable,
    NSBackingStoreBuffered,
    NSTextAlignmentCenter,
    NSTextAlignmentLeft,
    NSLineBreakByWordWrapping,
    NSViewWidthSizable,
    NSViewHeightSizable,
    NSFloatingWindowLevel,
    NSModalResponseOK,
)
from PyObjCTools import AppHelper

# ── 常量 ────────────────────────────────────────────────────────
def _get_config_path() -> str:
    """获取配置文件路径，兼容 py2app 打包后的 .app bundle。"""
    # 优先使用 ~/Library/Application Support/Pic2TeX/ 目录（用户可写）
    app_support = os.path.join(
        os.path.expanduser("~"), "Library", "Application Support", "Pic2TeX"
    )
    user_config = os.path.join(app_support, "config.yaml")
    if os.path.exists(user_config):
        return user_config

    # 如果运行在 .app bundle 中，将默认配置复制到用户目录
    if getattr(sys, "frozen", False):
        # py2app 打包后的资源目录
        bundle_dir = os.path.join(os.path.dirname(sys.executable), "..", "Resources")
        bundle_config = os.path.join(bundle_dir, "config.yaml")
        os.makedirs(app_support, exist_ok=True)
        if os.path.exists(bundle_config):
            import shutil
            shutil.copy2(bundle_config, user_config)
            return user_config
        return user_config  # 会在 load_config 中创建默认配置

    # 开发模式：使用脚本同目录
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yaml")


CONFIG_PATH = _get_config_path()
SCREENSHOT_PATH = os.path.join(tempfile.gettempdir(), "pic2tex_screenshot.png")

DEFAULT_CONFIG = {
    "api": {
        "base_url": "http://localhost:1234/v1",
        "api_key": "lm-studio",
        "model": "qwen2.5-vl-7b-instruct",
    },
    "shortcut": {
        "key": "5",
        "modifiers": ["ctrl", "shift"],
    },
}

SYSTEM_PROMPT = """You are an expert at reading images containing mathematical formulas, equations, and text.
Your task is to convert the content in the image to accurate LaTeX format.

Rules:
1. If the image contains math formulas, wrap them with appropriate LaTeX delimiters ($ for inline, $$ or \\[ \\] for display).
2. If the image contains plain text mixed with formulas, output them faithfully with proper LaTeX formatting.
3. If the image is a pure math expression, output ONLY the LaTeX code without any surrounding delimiters.
4. Be precise — every symbol, subscript, superscript, fraction, etc. must be exact.
5. Do NOT add explanations. Output ONLY the LaTeX content."""

USER_PROMPT = "Please convert the content shown in this image to LaTeX format. Output ONLY the LaTeX code, no explanations."


# ── 配置管理 ────────────────────────────────────────────────────
def load_config():
    """加载配置文件，不存在则创建默认配置。"""
    if not os.path.exists(CONFIG_PATH):
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    # 合并默认值
    merged = DEFAULT_CONFIG.copy()
    if cfg:
        for section in ("api", "shortcut"):
            if section in cfg:
                merged[section].update(cfg[section])
    return merged


def save_config(cfg):
    """保存配置到 YAML 文件。"""
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(cfg, f, default_flow_style=False, allow_unicode=True)


# ── 截屏 ────────────────────────────────────────────────────────
def take_screenshot() -> str | None:
    """
    调用 macOS 原生截屏工具 (screencapture -i) 进行交互式区域截屏。
    返回截图文件路径，用户取消则返回 None。
    """
    path = SCREENSHOT_PATH
    ret = subprocess.run(["screencapture", "-i", "-s", path], capture_output=True)
    if ret.returncode != 0 or not os.path.exists(path):
        return None
    # 检查文件是否为空（用户取消截屏时文件可能不存在或为空）
    if os.path.getsize(path) == 0:
        os.remove(path)
        return None
    return path


# ── 图片编码 ────────────────────────────────────────────────────
def encode_image_base64(image_path: str) -> str:
    """将图片编码为 base64 字符串。"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


# ── API 调用 ─────────────────────────────────────────────────────
def call_vision_api(image_path: str, config: dict) -> str:
    """
    调用 OpenAI 兼容的 Vision API 识别图片中的 LaTeX 内容。
    """
    api_cfg = config["api"]
    client = OpenAI(
        base_url=api_cfg["base_url"],
        api_key=api_cfg["api_key"],
    )

    b64 = encode_image_base64(image_path)
    image_url = f"data:image/png;base64,{b64}"

    response = client.chat.completions.create(
        model=api_cfg["model"],
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": USER_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": image_url},
                    },
                ],
            },
        ],
        max_tokens=4096,
        temperature=0.1,
    )

    return response.choices[0].message.content.strip()


# ── 全局快捷键监听 ───────────────────────────────────────────────
MODIFIER_MAP = {
    "ctrl": Quartz.kCGEventFlagMaskControl,
    "shift": Quartz.kCGEventFlagMaskShift,
    "cmd": Quartz.kCGEventFlagMaskCommand,
    "alt": Quartz.kCGEventFlagMaskAlternate,
    "option": Quartz.kCGEventFlagMaskAlternate,
}

KEY_CODE_MAP = {
    "0": 0x1D, "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15,
    "5": 0x17, "6": 0x16, "7": 0x1A, "8": 0x1C, "9": 0x19,
    "a": 0x00, "b": 0x0B, "c": 0x08, "d": 0x02, "e": 0x0E,
    "f": 0x03, "g": 0x05, "h": 0x04, "i": 0x22, "j": 0x26,
    "k": 0x28, "l": 0x25, "m": 0x2E, "n": 0x2D, "o": 0x1F,
    "p": 0x23, "q": 0x0C, "r": 0x0F, "s": 0x01, "t": 0x11,
    "u": 0x20, "v": 0x09, "w": 0x0D, "x": 0x07, "y": 0x10,
    "z": 0x06, "space": 0x31, "return": 0x24, "escape": 0x35,
}


class HotkeyListener:
    """监听全局快捷键（使用 Quartz Event Tap）。"""

    def __init__(self, key: str, modifiers: list[str], callback):
        self.target_keycode = KEY_CODE_MAP.get(key.lower())
        self.target_modifiers = 0
        for m in modifiers:
            flag = MODIFIER_MAP.get(m.lower(), 0)
            self.target_modifiers |= flag
        self.callback = callback
        self._tap = None

    def _event_callback(self, proxy, event_type, event, refcon):
        if event_type == Quartz.kCGEventKeyDown:
            keycode = Quartz.CGEventGetIntegerValueField(
                event, Quartz.kCGKeyboardEventKeycode
            )
            flags = Quartz.CGEventGetFlags(event)
            # 只比较我们关心的修饰键
            masked = flags & (
                Quartz.kCGEventFlagMaskControl
                | Quartz.kCGEventFlagMaskShift
                | Quartz.kCGEventFlagMaskCommand
                | Quartz.kCGEventFlagMaskAlternate
            )
            if keycode == self.target_keycode and masked == self.target_modifiers:
                # 在主线程执行回调
                self.callback()
        return event

    def start(self):
        """在后台线程启动事件监听。"""
        mask = Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown)
        self._tap = Quartz.CGEventTapCreate(
            Quartz.kCGSessionEventTap,
            Quartz.kCGHeadInsertEventTap,
            Quartz.kCGEventTapOptionDefault,
            mask,
            self._event_callback,
            None,
        )
        if self._tap is None:
            print("⚠️  无法创建事件监听。请在 系统设置 > 隐私与安全 > 辅助功能 中授予权限。")
            return

        source = Quartz.CFMachPortCreateRunLoopSource(None, self._tap, 0)
        loop = Quartz.CFRunLoopGetCurrent()
        Quartz.CFRunLoopAddSource(loop, source, Quartz.kCFRunLoopCommonModes)
        Quartz.CGEventTapEnable(self._tap, True)
        Quartz.CFRunLoopRun()


# ── 结果窗口 ─────────────────────────────────────────────────────
class ResultWindowController(NSObject):
    """展示 OCR 结果的窗口。"""

    def initWithResult_screenshot_(self, tex_result: str, screenshot_path: str | None):
        self = objc.super(ResultWindowController, self).init()
        if self is None:
            return None
        self._tex_result = tex_result
        self._screenshot_path = screenshot_path
        self._window = None
        return self

    def showWindow(self):
        # 窗口尺寸
        w, h = 680, 520
        screen = NSScreen.mainScreen().frame()
        x = (screen.size.width - w) / 2
        y = (screen.size.height - h) / 2

        self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, w, h),
            NSWindowStyleMaskTitled
            | NSWindowStyleMaskClosable
            | NSWindowStyleMaskResizable
            | NSWindowStyleMaskMiniaturizable,
            NSBackingStoreBuffered,
            False,
        )
        self._window.setTitle_("Pic2TeX - 结果")
        self._window.setLevel_(NSFloatingWindowLevel)
        self._window.setMinSize_((400, 300))

        content = self._window.contentView()
        content_frame = content.frame()

        y_offset = 10

        # ── 按钮行 ──
        btn_copy = NSButton.alloc().initWithFrame_(NSMakeRect(10, y_offset, 120, 36))
        btn_copy.setTitle_("复制 LaTeX")
        btn_copy.setBezelStyle_(1)
        btn_copy.setTarget_(self)
        btn_copy.setAction_(b"copyTex:")
        content.addSubview_(btn_copy)

        btn_close = NSButton.alloc().initWithFrame_(NSMakeRect(140, y_offset, 80, 36))
        btn_close.setTitle_("关闭")
        btn_close.setBezelStyle_(1)
        btn_close.setTarget_(self)
        btn_close.setAction_(b"closeWindow:")
        content.addSubview_(btn_close)

        y_offset += 46

        # ── LaTeX 结果文本区域 ──
        label = NSTextField.alloc().initWithFrame_(
            NSMakeRect(10, content_frame.size.height - 30, 200, 20)
        )
        label.setStringValue_("LaTeX 结果：")
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setEditable_(False)
        label.setSelectable_(False)
        label.setFont_(NSFont.boldSystemFontOfSize_(14))
        content.addSubview_(label)

        # 滚动文本视图
        text_height = content_frame.size.height - y_offset - 40
        scroll = NSScrollView.alloc().initWithFrame_(
            NSMakeRect(10, y_offset, content_frame.size.width - 20, text_height)
        )
        scroll.setHasVerticalScroller_(True)
        scroll.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
        scroll.setBorderType_(1)  # NSBezelBorder

        text_view = NSTextView.alloc().initWithFrame_(
            NSMakeRect(0, 0, content_frame.size.width - 20, text_height)
        )
        text_view.setString_(self._tex_result)
        text_view.setFont_(NSFont.fontWithName_size_("Menlo", 14))
        text_view.setEditable_(True)
        text_view.setSelectable_(True)
        text_view.setRichText_(False)
        text_view.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
        # 自动换行
        text_view.setHorizontallyResizable_(False)
        text_view.textContainer().setWidthTracksTextView_(True)

        scroll.setDocumentView_(text_view)
        content.addSubview_(scroll)

        self._text_view = text_view

        self._window.makeKeyAndOrderFront_(None)
        NSApp.activateIgnoringOtherApps_(True)

    def copyTex_(self, sender):
        """复制 LaTeX 到剪贴板。"""
        text = self._text_view.string()
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        pb.setString_forType_(text, NSStringPboardType)
        # 短暂反馈
        sender.setTitle_("已复制 ✓")

        def reset():
            time.sleep(1.5)
            try:
                sender.setTitle_("复制 LaTeX")
            except Exception:
                pass

        threading.Thread(target=reset, daemon=True).start()

    def closeWindow_(self, sender):
        self._window.close()


# ── 状态栏应用 ───────────────────────────────────────────────────
class Pic2TeXApp(NSObject):
    """状态栏菜单应用。"""

    def init(self):
        self = objc.super(Pic2TeXApp, self).init()
        if self is None:
            return None
        self._config = load_config()
        self._status_item = None
        self._result_controllers = []
        self._processing = False
        return self

    def applicationDidFinishLaunching_(self, notification):
        self._setup_status_bar()
        self._start_hotkey_listener()

    def _setup_status_bar(self):
        """创建状态栏图标和菜单。"""
        status_bar = NSStatusBar.systemStatusBar()
        self._status_item = status_bar.statusItemWithLength_(-1)  # NSVariableStatusItemLength
        self._status_item.setTitle_("𝑓(𝑥)")

        menu = NSMenu.alloc().init()

        shortcut_cfg = self._config["shortcut"]
        mod_str = "+".join(m.capitalize() for m in shortcut_cfg["modifiers"])
        key_str = shortcut_cfg["key"].upper()

        item_capture = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            f"截图识别 ({mod_str}+{key_str})", b"captureAndRecognize:", ""
        )
        item_capture.setTarget_(self)
        menu.addItem_(item_capture)

        menu.addItem_(NSMenuItem.separatorItem())

        item_settings = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "设置...", b"openSettings:", ""
        )
        item_settings.setTarget_(self)
        menu.addItem_(item_settings)

        item_about = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "关于", b"showAbout:", ""
        )
        item_about.setTarget_(self)
        menu.addItem_(item_about)

        menu.addItem_(NSMenuItem.separatorItem())

        item_quit = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "退出", b"terminate:", ""
        )
        menu.addItem_(item_quit)

        self._status_item.setMenu_(menu)

    def _start_hotkey_listener(self):
        """在后台线程启动全局快捷键监听。"""
        shortcut_cfg = self._config["shortcut"]
        listener = HotkeyListener(
            key=shortcut_cfg["key"],
            modifiers=shortcut_cfg["modifiers"],
            callback=self._on_hotkey,
        )
        t = threading.Thread(target=listener.start, daemon=True)
        t.start()

    def _on_hotkey(self):
        """快捷键触发时的回调，在主线程执行截屏和识别。"""
        self.performSelectorOnMainThread_withObject_waitUntilDone_(
            b"captureAndRecognize:", None, False
        )

    def captureAndRecognize_(self, sender):
        """截屏并调用 API 识别。"""
        if self._processing:
            return
        self._processing = True
        self._status_item.setTitle_("⏳")

        # 截屏需要在主线程中延迟一小点执行，让菜单关闭
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.3, self, b"doCapture:", None, False
        )

    def doCapture_(self, timer):
        """实际执行截屏和识别流程。"""
        screenshot_path = take_screenshot()
        if screenshot_path is None:
            self._status_item.setTitle_("𝑓(𝑥)")
            self._processing = False
            return

        # 在后台线程调用 API
        threading.Thread(
            target=self._call_api_thread,
            args=(screenshot_path,),
            daemon=True,
        ).start()

    def _call_api_thread(self, screenshot_path: str):
        """后台线程：调用 API 并在主线程展示结果。"""
        try:
            result = call_vision_api(screenshot_path, self._config)
            self.performSelectorOnMainThread_withObject_waitUntilDone_(
                b"showResult:", {"result": result, "path": screenshot_path}, False
            )
        except Exception as e:
            error_msg = f"API 调用失败:\n{e}"
            self.performSelectorOnMainThread_withObject_waitUntilDone_(
                b"showError:", error_msg, False
            )

    def showResult_(self, info):
        """在主线程展示结果窗口。"""
        self._status_item.setTitle_("𝑓(𝑥)")
        self._processing = False
        result = info["result"]
        path = info["path"]

        ctrl = ResultWindowController.alloc().initWithResult_screenshot_(result, path)
        ctrl.showWindow()
        # 保持引用防止被 GC
        self._result_controllers.append(ctrl)

    def showError_(self, error_msg):
        """在主线程展示错误。"""
        self._status_item.setTitle_("𝑓(𝑥)")
        self._processing = False

        alert = NSAlert.alloc().init()
        alert.setMessageText_("识别失败")
        alert.setInformativeText_(error_msg)
        alert.addButtonWithTitle_("确定")
        alert.runModal()

    def openSettings_(self, sender):
        """打开设置窗口。"""
        settings_ctrl = SettingsWindowController.alloc().initWithConfig_(self._config)
        settings_ctrl.setDelegate_(self)
        settings_ctrl.showWindow()
        self._result_controllers.append(settings_ctrl)

    def onConfigUpdated_(self, new_config):
        """配置更新回调。"""
        self._config = new_config
        save_config(new_config)

    def showAbout_(self, sender):
        alert = NSAlert.alloc().init()
        alert.setMessageText_("Pic2TeX")
        alert.setInformativeText_(
            "截图转 LaTeX 工具\n\n"
            "通过快捷键截屏，调用大模型 API 将图片中的\n"
            "数学公式和文本转换为精确的 LaTeX 格式。\n\n"
            "支持 OpenAI 兼容 API（Qwen / LM Studio 等）"
        )
        alert.addButtonWithTitle_("确定")
        alert.runModal()


# ── 设置窗口 ─────────────────────────────────────────────────────
class SettingsWindowController(NSObject):
    """设置窗口控制器。"""

    def initWithConfig_(self, config: dict):
        self = objc.super(SettingsWindowController, self).init()
        if self is None:
            return None
        self._config = config.copy()
        self._config["api"] = config["api"].copy()
        self._config["shortcut"] = config["shortcut"].copy()
        self._window = None
        self._delegate = None
        return self

    def setDelegate_(self, delegate):
        self._delegate = delegate

    def showWindow(self):
        w, h = 500, 320
        screen = NSScreen.mainScreen().frame()
        x = (screen.size.width - w) / 2
        y = (screen.size.height - h) / 2

        self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, w, h),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered,
            False,
        )
        self._window.setTitle_("Pic2TeX - 设置")
        self._window.setLevel_(NSFloatingWindowLevel)

        content = self._window.contentView()
        api_cfg = self._config["api"]

        row_y = h - 60
        row_h = 30
        label_w = 100
        input_w = 370

        # API Base URL
        self._add_label(content, "API 地址:", 10, row_y, label_w)
        self._input_url = self._add_input(
            content, api_cfg["base_url"], label_w + 10, row_y, input_w
        )
        row_y -= row_h + 10

        # API Key
        self._add_label(content, "API Key:", 10, row_y, label_w)
        self._input_key = self._add_input(
            content, api_cfg["api_key"], label_w + 10, row_y, input_w
        )
        row_y -= row_h + 10

        # Model
        self._add_label(content, "模型:", 10, row_y, label_w)
        self._input_model = self._add_input(
            content, api_cfg["model"], label_w + 10, row_y, input_w
        )
        row_y -= row_h + 10

        # 快捷键说明
        shortcut_cfg = self._config["shortcut"]
        mod_str = "+".join(m.capitalize() for m in shortcut_cfg["modifiers"])
        key_str = shortcut_cfg["key"].upper()
        self._add_label(content, f"快捷键: {mod_str}+{key_str}", 10, row_y, 300)
        row_y -= 10

        # 提示
        row_y -= row_h
        hint = self._add_label(
            content, "修改快捷键请编辑 config.yaml 文件后重启应用", 10, row_y, 460
        )
        hint.setTextColor_(NSColor.secondaryLabelColor())
        hint.setFont_(NSFont.systemFontOfSize_(11))

        # 保存按钮
        row_y -= row_h + 10
        btn_save = NSButton.alloc().initWithFrame_(NSMakeRect(10, row_y, 100, 36))
        btn_save.setTitle_("保存")
        btn_save.setBezelStyle_(1)
        btn_save.setTarget_(self)
        btn_save.setAction_(b"saveSettings:")
        content.addSubview_(btn_save)

        btn_cancel = NSButton.alloc().initWithFrame_(NSMakeRect(120, row_y, 100, 36))
        btn_cancel.setTitle_("取消")
        btn_cancel.setBezelStyle_(1)
        btn_cancel.setTarget_(self)
        btn_cancel.setAction_(b"cancelSettings:")
        content.addSubview_(btn_cancel)

        self._window.makeKeyAndOrderFront_(None)
        NSApp.activateIgnoringOtherApps_(True)

    def _add_label(self, parent, text, x, y, w):
        label = NSTextField.alloc().initWithFrame_(NSMakeRect(x, y, w, 22))
        label.setStringValue_(text)
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setEditable_(False)
        label.setSelectable_(False)
        label.setFont_(NSFont.systemFontOfSize_(13))
        parent.addSubview_(label)
        return label

    def _add_input(self, parent, value, x, y, w):
        field = NSTextField.alloc().initWithFrame_(NSMakeRect(x, y, w, 24))
        field.setStringValue_(value)
        field.setFont_(NSFont.fontWithName_size_("Menlo", 12))
        field.setBezeled_(True)
        field.setEditable_(True)
        parent.addSubview_(field)
        return field

    def saveSettings_(self, sender):
        self._config["api"]["base_url"] = str(self._input_url.stringValue())
        self._config["api"]["api_key"] = str(self._input_key.stringValue())
        self._config["api"]["model"] = str(self._input_model.stringValue())

        if self._delegate and hasattr(self._delegate, "onConfigUpdated_"):
            self._delegate.onConfigUpdated_(self._config)

        self._window.close()

    def cancelSettings_(self, sender):
        self._window.close()


# ── 主入口 ───────────────────────────────────────────────────────
def main():
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(1)  # NSApplicationActivationPolicyAccessory

    delegate = Pic2TeXApp.alloc().init()
    app.setDelegate_(delegate)

    print("Pic2TeX 已启动！")
    shortcut_cfg = delegate._config["shortcut"]
    mod_str = "+".join(m.capitalize() for m in shortcut_cfg["modifiers"])
    key_str = shortcut_cfg["key"].upper()
    print(f"快捷键: {mod_str}+{key_str}")
    print("点击状态栏 𝑓(𝑥) 图标可访问菜单。")

    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
