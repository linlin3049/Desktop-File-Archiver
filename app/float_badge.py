"""悬浮球：桌面常驻小胶囊，点击展开/收起对应的归档小窗口；
拖文件到悬浮球可按配置「直接归档」或「打开小窗口并预览」。"""
import os
import tkinter as tk

from . import config, ui_theme

try:
    from tkinterdnd2 import DND_FILES
    DND_AVAILABLE = True
except Exception:
    DND_FILES = None
    DND_AVAILABLE = False

MAGIC = "#010203"
BADGE_W = 124
BADGE_H = 42

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk
    PIL_OK = True
except Exception:
    PIL_OK = False


def _font(size, bold=False):
    for fp in ("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
               "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


class FloatBadge:
    def __init__(self, master, pid, app):
        self.pid = pid
        self.app = app
        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=MAGIC)
        try:
            self.win.attributes("-transparentcolor", MAGIC)
        except Exception:
            pass
        self.label = tk.Label(self.win, bd=0, bg=MAGIC, cursor="hand2")
        self.label.pack(fill="both", expand=True)
        self._photo = None
        self._press = None
        self._moved = False
        self._place_initial()
        self.label.bind("<Button-1>", self._on_press)
        self.label.bind("<B1-Motion>", self._on_drag)
        self.label.bind("<ButtonRelease-1>", self._on_release)
        self.label.bind("<Button-3>", self._on_right_click)
        self.win.bind("<Button-3>", self._on_right_click)
        self.win.bind("<Configure>", lambda e: self._paint())
        if DND_AVAILABLE:
            try:
                self.win.drop_target_register(DND_FILES)
                self.win.dnd_bind("<<Drop>>", self._on_drop)
                self.label.drop_target_register(DND_FILES)
                self.label.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass
        self.apply_skin(config.skin_of(pid))

    # ---------- 位置 ----------
    def _place_initial(self):
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        saved = (config.get("float_pos") or {}).get(self.pid)
        if saved and len(saved) >= 2 and 0 <= saved[0] < sw - 40 and 0 <= saved[1] < sh - 40:
            self.win.geometry(f"{BADGE_W}x{BADGE_H}+{saved[0]}+{saved[1]}")
            return
        ids = [p["id"] for p in config.projects()]
        idx = ids.index(self.pid) if self.pid in ids else 0
        x = sw - BADGE_W - 24
        y = 110 + idx * (BADGE_H + 14)
        self.win.geometry(f"{BADGE_W}x{BADGE_H}+{x}+{y}")

    def _save_pos(self):
        try:
            geo = self.win.geometry()
            tail = geo.split("+", 1)[1]
            x, y = tail.split("+")[:2]
            pos = config.get("float_pos") or {}
            pos[self.pid] = [int(x), int(y)]
            config.set_value("float_pos", pos, save_now=False)
        except Exception:
            pass

    # ---------- 绘制 ----------
    def apply_skin(self, name=None):
        self.skin_name = name or config.skin_of(self.pid)
        self._paint()

    def _paint(self):
        if not PIL_OK:
            self.label.configure(text=config.project_name(self.pid), bg="#E9A55C", fg="#4A2E1C")
            return
        try:
            s = ui_theme.skin(self.skin_name)
            im = Image.new("RGB", (BADGE_W, BADGE_H), MAGIC)
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([1, 1, BADGE_W - 2, BADGE_H - 2], radius=18,
                                fill=s["panel"], outline=s["accent"], width=2)
            # 左侧小圆点 + 目标文件夹意象
            d.ellipse([11, BADGE_H // 2 - 6, 23, BADGE_H // 2 + 6], fill=s["accent"])
            name = config.project_name(self.pid)
            maxw = BADGE_W - 40
            f = _font(15, bold=True)
            while name and d.textlength(name, font=f) > maxw:
                name = name[:-1]
            if name != config.project_name(self.pid) and len(name) > 1:
                name = name[:-1] + "…"
            d.text((32, (BADGE_H - 17) / 2), name, font=f, fill=s["fg"])
            self._photo = ImageTk.PhotoImage(im)
            self.label.configure(image=self._photo, text="")
        except Exception:
            # 兜底：图片绘制失败时用纯色胶囊+文字，绝不让透明窗口变成隐形球
            try:
                s = ui_theme.skin(self.skin_name)
                self.label.configure(image="", text=config.project_name(self.pid),
                                     bg=s["panel"], fg=s["fg"],
                                     font=("Microsoft YaHei UI", 10, "bold"))
            except Exception:
                pass

    def refresh_title(self):
        self._paint()

    # ---------- 交互 ----------
    def _on_press(self, event):
        self._press = (event.x_root, event.y_root)
        self._moved = False

    def _on_drag(self, event):
        if not self._press:
            return
        dx = event.x_root - self._press[0]
        dy = event.y_root - self._press[1]
        if abs(dx) + abs(dy) < 3:
            return
        self._moved = True
        x = self.win.winfo_x() + dx
        y = self.win.winfo_y() + dy
        self.win.geometry(f"+{x}+{y}")
        self._press = (event.x_root, event.y_root)

    def _on_release(self, event):
        was_moved = self._moved
        self._press = None
        self._moved = False
        if was_moved:
            self._save_pos()
            return
        # 点击：切换对应小窗口
        if self.app:
            self.app.toggle_badge_window(self.pid)

    def _on_drop(self, event):
        try:
            paths = self.win.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        paths = [p.strip().strip("{}") for p in paths if p.strip()]
        paths = [p for p in paths if os.path.isfile(p)]
        if paths and self.app:
            self.app.handle_badge_drop(self.pid, paths)

    def _on_right_click(self, event):
        """右键菜单：换皮肤 / 展开收起 / 关闭当前项目 / 退出全部。"""
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="展开 / 收起窗口", command=lambda: self.app.toggle_badge_window(self.pid))
        # 换皮肤子菜单：同时作用于该项目的小窗口与悬浮球
        skin_menu = tk.Menu(m, tearoff=0)
        cur = config.skin_of(self.pid)
        for key, val in ui_theme.SKINS.items():
            skin_menu.add_command(label=("● " if key == cur else "   ") + val["label"],
                                  command=lambda k=key: self.app.set_project_skin(self.pid, k))
        m.add_cascade(label="换皮肤", menu=skin_menu)
        m.add_separator()
        n = len(config.projects())
        m.add_command(label="关闭当前项目（仅此窗口）",
                      command=lambda: self.app.close_badge_project(self.pid))
        m.add_command(label="退出全部", command=lambda: self.app.exit_all())
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def center(self):
        """返回悬浮球中心的屏幕坐标，供展开动画用。"""
        self.win.update_idletasks()
        return (self.win.winfo_x() + BADGE_W // 2, self.win.winfo_y() + BADGE_H // 2)

    def show(self):
        self.win.deiconify()
        self.win.lift()

    def hide(self):
        self.win.withdraw()

    def destroy(self):
        try:
            self.win.destroy()
        except Exception:
            pass
