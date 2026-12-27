#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""桌面文件归档助手 - 入口"""
import ctypes
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox

# 高 DPI 感知：让 Tk 按系统真实 DPI 渲染字体，避免中文发虚/发糊
# 关键：不能强制 tk scaling=1.0，否则高分屏上 10pt 字会被压成小点阵，看起来又小又模糊
try:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # PER_MONITOR_AWARE_V2
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass

if getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(sys.executable))

from app import (classifier, config, db, drop_windows, float_badge,
                 rules, settings_ui, ui_theme, watcher)

VERSION = config.VERSION

_MUTEX_NAME = "FileNest_Single_Instance_v1_0_0"
_mutex_handle = None   # 持有句柄，防止被 GC 释放导致锁失效


def acquire_single_instance():
    """命名互斥体实现单实例；返回 True 表示本进程是唯一实例。"""
    global _mutex_handle
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _mutex_handle = kernel32.CreateMutexW(None, True, _MUTEX_NAME)
        if not _mutex_handle:
            return True
        # ERROR_ALREADY_EXISTS = 183
        return ctypes.get_last_error() != 183
    except Exception:
        return True


def focus_existing_instance():
    """已有实例在运行时，激活它可见的悬浮球/小窗口（主窗口常处于隐藏状态）。"""
    try:
        user32 = ctypes.windll.user32
        from ctypes import wintypes
        title = f"桌面文件归档助手  v{VERSION}"
        hwnd = user32.FindWindowW(None, title)
        # 悬浮球模式下主窗口是隐藏的，FindWindowW 可能找不到；改用枚举找回可见窗口
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        hits = []

        def _cb(h, _lp):
            n = user32.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(h, buf, n + 1)
            if buf.value == title and user32.IsWindowVisible(h):
                hits.append(h)
            return True

        user32.EnumWindows(WNDENUMPROC(_cb), 0)
        for h in ([hwnd] if hwnd else []) + hits:
            if user32.IsWindowVisible(h):
                user32.ShowWindow(h, 9)   # SW_RESTORE
                user32.SetForegroundWindow(h)
                return
    except Exception:
        pass


class App:
    def __init__(self):
        config.ensure_roots()
        rules.seed_presets()
        self.root = drop_windows.create_root()
        # 按每英寸真实像素数计算 scaling，字体才清晰；只提高不降低
        try:
            dpi = self.root.winfo_fpixels("1i")
            scaled = dpi / 72.0
            if scaled > 1.0:
                self.root.tk.call("tk", "scaling", scaled)
        except Exception:
            pass
        self.root.title(f"桌面文件归档助手  v{VERSION}")
        try:
            ico = config.asset_path(os.path.join("assets", "app.ico"))
            if os.path.isfile(ico):
                self.root.iconbitmap(ico)
        except Exception:
            pass
        self.root.geometry("1000x680")
        self.root.minsize(880, 600)
        self.main_skin = config.get("main_skin", "cat")
        ui_theme.configure_ttk(ttk.Style(self.root), self.main_skin)
        self.root.configure(bg=ui_theme.skin(self.main_skin)["bg"])
        ui_theme.apply_window_caption(self.root, self.main_skin)
        self._build_tabs()
        self.drop_windows = []
        self.badges = []
        self.sync_windows()
        self.sync_badges()
        # 等原生窗口框架完全就绪后再设一次 DWM 标题栏配色
        self.root.after(60, lambda: ui_theme.apply_window_caption(self.root, self.main_skin))
        self.watcher = watcher.FolderWatcher(log=self.log)
        if config.get("auto_classify_enabled", False) and config.get("watch_tasks"):
            self.watcher.start()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.log("就绪。把文件拖到桌面归档项目窗口即可开始。")

    # ---------- UI ----------
    def apply_main_skin(self, name):
        """切换主界面主题；小窗口各自主题不受影响。"""
        self.main_skin = name
        config.set_value("main_skin", name)
        s = ui_theme.configure_ttk(ttk.Style(self.root), name)
        self.root.configure(bg=s["bg"])
        ui_theme.apply_window_caption(self.root, name)
        if getattr(self, "settings_tab", None) and hasattr(self.settings_tab, "apply_theme_bg"):
            self.settings_tab.apply_theme_bg()
        self.log(f"主界面主题已切换：{ui_theme.SKINS.get(name, {}).get('label', name)}")

    def _build_tabs(self):
        # 只剩设置一页，不再套外层 Notebook 标签栏，直接铺满主窗口
        self.settings_tab = settings_ui.SettingsTab(self.root, self)
        self.settings_tab.pack(fill="both", expand=True)

    # ---------- 项目窗口 ----------
    def sync_windows(self):
        ids = [p["id"] for p in config.projects()]
        for w in list(self.drop_windows):
            if w.pid not in ids:
                w.destroy()
                self.drop_windows.remove(w)
        # 双保险：已删除项目的悬浮球也要销毁，避免残留球持有旧 pid，
        # 拖文件进去时识别/归档到上一个（已删除）项目的文件夹。
        for b in list(self.badges):
            if b.pid not in ids:
                b.destroy()
                self.badges.remove(b)
        for pid in ids:
            if not any(w.pid == pid for w in self.drop_windows):
                w = drop_windows.DropWindow(self.root, pid, on_archived=self.on_archived,
                                            on_collapse=self.collapse_badge_window,
                                            on_close=self.close_badge_window)
                self.drop_windows.append(w)
        float_on = bool(config.get("float_enabled", True))
        for w in self.drop_windows:
            w.set_title(config.project_name(w.pid))
            # 悬浮球开启时小窗口默认收起，由悬浮球点击展开；关闭悬浮球时按原设置显示
            w.set_visible(config.is_visible(w.pid) and not float_on)
        for b in self.badges:
            b.refresh_title(); b.apply_skin(config.skin_of(b.pid))

    def sync_badges(self):
        """按配置同步悬浮球：仅对可见项目创建，开关关闭时全部销毁。"""
        enabled = bool(config.get("float_enabled", True))
        visible_ids = [p["id"] for p in config.projects() if config.is_visible(p["id"])]
        if not enabled:
            for b in list(self.badges):
                b.destroy()
            self.badges = []
            return
        for b in list(self.badges):
            if b.pid not in visible_ids:
                b.destroy()
                self.badges.remove(b)
        for pid in visible_ids:
            if not any(b.pid == pid for b in self.badges):
                self.badges.append(float_badge.FloatBadge(self.root, pid, self))
        for b in self.badges:
            b.show()
            b.refresh_title()

    def refresh_badges(self):
        """设置页改动项目可见性/换肤/开关后调用：同时刷新小窗口与悬浮球。"""
        self.sync_windows()
        self.sync_badges()

    def window_for(self, pid):
        for w in self.drop_windows:
            if w.pid == pid:
                return w
        return None

    def badge_for(self, pid):
        for b in self.badges:
            if b.pid == pid:
                return b
        return None

    # ---------- 悬浮球回调 ----------
    def toggle_badge_window(self, pid):
        """点击悬浮球：展开时球消失、窗口从球位置放大；收起时窗口隐藏、球重现。"""
        w = self.window_for(pid)
        if not w:
            return
        b = self.badge_for(pid)
        if w.is_visible():
            # 收起：窗口隐藏，悬浮球重现
            w.hide()
            if b:
                b.show()
            self.log(f"已收起「{config.project_name(pid)}」窗口")
        else:
            # 展开：悬浮球先隐藏，窗口从球位置展开成完整窗口
            center = b.center() if b else None
            if b:
                b.hide()
            w.show_expand(center)
            self.log(f"已展开「{config.project_name(pid)}」窗口，点顶栏「收起」按钮可回到悬浮球")

    def collapse_badge_window(self, pid):
        """小窗口点顶栏「收起」按钮（悬浮球模式）：收起窗口并让悬浮球重现。"""
        w = self.window_for(pid)
        if w:
            w.hide()
        b = self.badge_for(pid)
        if b:
            b.show()
        self.log(f"已收起「{config.project_name(pid)}」窗口，点悬浮球可再次展开")

    def close_badge_window(self, pid):
        """小窗口点顶栏×：关闭当前悬浮窗并关掉悬浮球。

        恢复入口在设置页「显示此窗口」勾选框。
        """
        self.close_badge_project(pid)

    def set_project_skin(self, pid, skin_key):
        """悬浮球右键换皮肤：同步更新小窗口与悬浮球。"""
        config.set_value("skin_" + pid, skin_key)
        w = self.window_for(pid)
        if w:
            w.apply_skin(skin_key)
        b = self.badge_for(pid)
        if b:
            b.apply_skin(skin_key)
        self.log(f"「{config.project_name(pid)}」主题已切换：{ui_theme.SKINS.get(skin_key, {}).get('label', skin_key)}")

    def close_badge_project(self, pid):
        """仅关闭当前项目：销毁该悬浮球并隐藏对应窗口，不改其他项目。"""
        b = self.badge_for(pid)
        if b:
            self.badges.remove(b)
            b.destroy()
        w = self.window_for(pid)
        if w:
            w.hide()
        # 该项目设为不可见，避免下次启动又冒出来；设置页可重新勾选显示
        cfg = config.load()
        cfg.setdefault("show_projects", {})[pid] = False
        config.save()
        self.log(f"已关闭「{config.project_name(pid)}」，可在设置→显示此窗口重新开启")

    def exit_all(self):
        """退出全部：直接走统一退出流程（无需二次确认）。"""
        self.on_close()

    def handle_badge_drop(self, pid, paths):
        action = config.get("float_drop_action", "auto")
        w = self.window_for(pid)
        if action == "preview":
            # 打开小窗口并进入预览（用户可逐个指定文件夹）：球隐藏、窗口展开
            if w:
                b = self.badge_for(pid)
                center = b.center() if b else None
                if b:
                    b.hide()
                w.show_expand(center)
                w.add_paths(paths)
            self.log(f"已在「{config.project_name(pid)}」窗口预览 {len(paths)} 个文件")
            return
        # auto：直接归档，不预览；白名单文件跳过
        whitelisted = [p for p in paths if db.is_whitelisted(p, pid)]
        todo = [p for p in paths if not db.is_whitelisted(p, pid)]
        done, failed, _batch = classifier.archive_paths(todo, pid)
        msg = f"已直接归档 {len(done)} 项（未预览）"
        if whitelisted:
            msg += f"\n白名单跳过 {len(whitelisted)} 项（不识别）"
        if failed:
            msg += "\n失败：" + "、".join(f"{n}:{e}" for n, e in failed[:3])
        if done:
            msg += "\n归错了可点小窗口底部「撤销回退」。"
        messagebox.showinfo("悬浮球归档完成", msg)
        self.log(f"悬浮球直接归档 {len(done)} 项到「{config.project_name(pid)}」")
        self.on_archived()

    # ---------- 回调 ----------
    def log(self, text):
        """顶部状态栏已移除，日志仅保留调用接口供内部模块使用。"""
        return

    def on_archived(self):
        self.settings_tab.load_rules()

    def restart_watcher(self):
        self.watcher.stop()
        if config.get("auto_classify_enabled", False) and config.get("watch_tasks"):
            self.watcher = watcher.FolderWatcher(log=self.log)
            self.watcher.start()
        else:
            self.log("自动归类已关闭")

    def on_close(self):
        """退出：不做二次确认，直接清理悬浮球与窗口后关闭。"""
        self.watcher.stop()
        for w in self.drop_windows:
            w._save_geometry()
        config.save()
        # 先清理悬浮球与窗口（含悬停提示条/定时器），再销毁主窗口，
        # 避免无边框 topmost 提示条残留在桌面
        for b in list(self.badges):
            try:
                b.destroy()
            except Exception:
                pass
        self.badges = []
        for w in list(self.drop_windows):
            try:
                w.destroy()
            except Exception:
                pass
        self.drop_windows = []
        self.root.destroy()


def main():
    if not acquire_single_instance():
        focus_existing_instance()
        return
    App().root.mainloop()


if __name__ == "__main__":
    main()
