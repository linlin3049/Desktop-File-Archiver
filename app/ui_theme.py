"""5 套原创皮肤（含卡通/花边/科技边框图）与通用控件样式"""
import os
import tkinter as tk
from tkinter import ttk

from . import config

SKINS = {
    "cat": {"label": "橘猫暖屋", "img": "skin1.png", "bg": "#FFF6EC", "panel": "#FFECD3",
            "accent": "#E28C3A", "fg": "#5A3A2A", "muted": "#9A7256", "btn": "#E9A55C",
            "btn_fg": "#4A2E1C", "drop": "#FFFBF5", "card": "#FDEFD9", "border": "#EAD4B9"},
    "lace": {"label": "花边花园", "img": "skin2.png", "bg": "#FDF5F3", "panel": "#FBE3E6",
             "accent": "#C9708A", "fg": "#5A3F48", "muted": "#9B7A83", "btn": "#E7B4C1",
             "btn_fg": "#4A333E", "drop": "#FEF9F7", "card": "#FBE9EC", "border": "#EED5DA"},
    "tech": {"label": "科技电路", "img": "skin3.png", "bg": "#122630", "panel": "#0C1B23",
             "accent": "#4DD0E1", "fg": "#E0F7FA", "muted": "#80CBC4", "btn": "#1A4A5A",
             "btn_fg": "#E0F7FA", "drop": "#1A3540", "card": "#193540", "border": "#2B5160"},
    "forest": {"label": "森林伙伴", "img": "skin4.png", "bg": "#F4FAEC", "panel": "#E4F1D3",
               "accent": "#5E8B3C", "fg": "#2E4A22", "muted": "#6F8B5C", "btn": "#B9D79A",
               "btn_fg": "#2E4A22", "drop": "#FBFEf6", "card": "#ECF5E0", "border": "#D2E3BE"},
    "space": {"label": "太空星球", "img": "skin5.png", "bg": "#F7F3FC", "panel": "#EADFF5",
              "accent": "#7E57C2", "fg": "#3B2A55", "muted": "#8A76A6", "btn": "#CDB8E8",
              "btn_fg": "#3B2A55", "drop": "#FCFAFE", "card": "#F0E7FB", "border": "#DCCCEB"},
}


def skin(name):
    return SKINS.get(name, SKINS["cat"])


def skin_image(name):
    path = config.asset_path(os.path.join("assets", "skins", skin(name)["img"]))
    if not os.path.exists(path):
        path = config.asset_path(os.path.join("assets", "skins", "skin1.png"))
    return path


_SKIN_CACHE = {}


def skin_background(name, w, h, border=38):
    """按窗口尺寸程序化绘制皮肤背景。

    四边固定像素装饰（爪印/花/电路/树叶/星星），中间低对比浅色底，
    任意尺寸都清晰、装饰不被拉伸、不遮挡内容。返回可赋给 Label 的 PhotoImage。
    """
    w, h = max(220, int(w)), max(240, int(h))
    key = (name, w, h)
    if key in _SKIN_CACHE:
        return _SKIN_CACHE[key]
    photo = None
    try:
        from PIL import ImageTk
        from . import skin_render
        im = skin_render.render(name, w, h)
        photo = ImageTk.PhotoImage(im)
    except Exception as e:
        print("skin_background error:", e)
    if len(_SKIN_CACHE) > 24:
        _SKIN_CACHE.clear()
    _SKIN_CACHE[key] = photo
    return photo


def mascot_image(name):
    """皮肤对应的原创吉祥物小图；没有则不显示"""
    idx = list(SKINS).index(name) + 1 if name in SKINS else 1
    path = config.asset_path(os.path.join("assets", "skins", f"mascot{idx}.png"))
    return path if os.path.exists(path) else None


_BANNER_CACHE = {}

# 自绘复选框指示器（clam 默认选中是「×」，改成对勾「✓」，并随皮肤配色）
_CHECK_IMAGES = {}


def _check_indicator(name, s):
    """返回 (未选, 选中, 未选禁用, 选中禁用) 四张 PhotoImage。"""
    from PIL import Image, ImageDraw, ImageTk
    accent, drop, muted, fg = s["accent"], s["drop"], s["muted"], s["fg"]

    def make(checked, disabled=False):
        im = Image.new("RGBA", (18, 18), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        fill = drop if disabled else (accent if checked else drop)
        outline = muted
        d.rounded_rectangle([1, 1, 16, 16], radius=3,
                            fill=fill, outline=outline, width=2)
        if checked:
            tick = muted if disabled else "#FFFFFF"
            d.line([(4, 9), (7, 12), (14, 5)], fill=tick, width=2)
        return ImageTk.PhotoImage(im)

    return (make(False), make(True), make(False, True), make(True, True))


def _apply_check_indicator(style, name, s):
    elem = "Check_%s.indicator" % name
    if elem not in style.element_names():
        imgs = _check_indicator(name, s)
        _CHECK_IMAGES[elem] = imgs
        style.element_create(elem, "image", imgs[0],
                             ("selected disabled", imgs[3]),
                             ("disabled", imgs[2]),
                             ("selected", imgs[1]))
    style.layout("TCheckbutton", [
        ("Checkbutton.padding", {"sticky": "nswe", "children": [
            (elem, {"side": "left", "sticky": ""}),
            ("Checkbutton.focus", {"side": "left", "sticky": "we", "children": [
                ("Checkbutton.label", {"sticky": "nswe"})
            ]})
        ]})
    ])


def banner_image(name):
    """顶栏主题横幅：纯色渐变 + 主题名，程序绘制，无外部素材、不涉及侵权。
    返回需调用方保持引用的 PhotoImage（本函数也做缓存）。"""
    s = skin(name)
    key = name
    if key in _BANNER_CACHE:
        return _BANNER_CACHE[key]
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageTk
        w, h = 96, 28
        im = Image.new("RGB", (w, h), s["panel"])
        d = ImageDraw.Draw(im)
        # 水平渐变：panel -> accent（柔和）
        c1 = tuple(int(s["panel"][i:i + 2], 16) for i in (1, 3, 5))
        c2 = tuple(int(s["accent"][i:i + 2], 16) for i in (1, 3, 5))
        for x in range(w):
            t = x / max(1, w - 1)
            col = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
            d.line([(x, 0), (x, h - 1)], fill=col)
        # 左侧小圆点装饰
        d.ellipse([5, 9, 15, 19], fill=s["btn"], outline=s["fg"])
        # 主题名
        font = None
        for fp in ("C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc"):
            if os.path.exists(fp):
                try:
                    font = ImageFont.truetype(fp, 12)
                    break
                except Exception:
                    pass
        txt = s["label"]
        fg = tuple(int(s["fg"][i:i + 2], 16) for i in (1, 3, 5))
        d.text((20, (h - 14) / 2), txt, font=font, fill=fg)
        photo = ImageTk.PhotoImage(im)
        _BANNER_CACHE[key] = photo
        return photo
    except Exception:
        return None


class ToolTip:
    """鼠标悬停 0.8 秒后显示功能说明"""

    def __init__(self, widget, text, delay=800):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.tip = None
        self.after_id = None
        widget.bind("<Enter>", self._enter)
        widget.bind("<Leave>", self._leave)
        widget.bind("<ButtonPress>", self._leave)

    def _enter(self, event=None):
        self.after_id = self.widget.after(self.delay, self._show)

    def _leave(self, event=None):
        if self.after_id:
            try:
                self.widget.after_cancel(self.after_id)
            except Exception:
                pass
        self.after_id = None
        if self.tip:
            self.tip.destroy()
            self.tip = None

    def _show(self):
        if self.tip or not self.widget.winfo_exists():
            return
        x = self.widget.winfo_pointerx() + 14
        y = self.widget.winfo_pointery() + 18
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        # 瞬态窗口：父窗口隐藏/销毁时提示条一起消失，避免黑底提示残留桌面
        try:
            self.tip.transient(self.widget.winfo_toplevel())
        except Exception:
            pass
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg="#263238", fg="#FFFFFF",
                 font=("Microsoft YaHei UI", 11), padx=8, pady=4).pack()
        self.tip.attributes("-topmost", True)


def configure_ttk(style, skin_name=None):
    """按主题配置主界面 ttk 样式。skin_name 为空时读取大窗口主题 main_skin。"""
    s = skin(skin_name or config.get("main_skin", "cat"))
    bg, fg = s["bg"], s["fg"]
    panel, drop, accent = s["panel"], s["drop"], s["accent"]
    btn, btn_fg, muted = s["btn"], s["btn_fg"], s["muted"]
    try:
        style.theme_use("clam")
    except Exception:
        pass
    # 整体圆润：Round SSElement 让按钮/输入框/标签页带圆角
    try:
        style.element_create("Round.TButton.border", "from", "clam")
    except Exception:
        pass
    style.configure("TFrame", background=bg)
    style.configure("TLabel", background=bg, foreground=fg, font=("Microsoft YaHei UI", 11))
    style.configure("TButton", background=btn, foreground=btn_fg, font=("Microsoft YaHei UI", 11),
                    padding=(12, 6), borderwidth=0, relief="flat")
    style.map("TButton", background=[("active", accent)], foreground=[("active", bg)])
    style.configure("TCheckbutton", background=bg, foreground=fg, font=("Microsoft YaHei UI", 11),
                    selectcolor=drop)
    try:
        _apply_check_indicator(style, skin_name or config.get("main_skin", "cat"), s)
    except Exception:
        pass
    style.configure("TRadiobutton", background=bg, foreground=fg, font=("Microsoft YaHei UI", 11),
                    selectcolor=drop)
    try:
        style.configure("TSpinbox", fieldbackground=drop, foreground=fg, padding=(6, 4))
        style.map("TSpinbox",
                  fieldbackground=[("readonly", drop), ("disabled", drop), ("!disabled", drop)],
                  foreground=[("readonly", fg), ("disabled", muted)])
    except Exception:
        pass
    style.configure("TEntry", fieldbackground=drop, foreground=fg,
                    padding=(8, 5), borderwidth=1, relief="groove")
    style.configure("TCombobox", fieldbackground=drop, foreground=fg, padding=(6, 4))
    style.configure("Inline.TEntry", fieldbackground=drop, foreground=fg,
                    padding=(3, 1), borderwidth=1, relief="flat")
    style.configure("Inline.TCombobox", fieldbackground=drop, foreground=fg,
                    padding=(2, 1), borderwidth=1, relief="flat")
    style.configure("Inline.TButton", background=btn, foreground=btn_fg,
                    font=("Microsoft YaHei UI", 10), padding=(2, 1),
                    borderwidth=0, relief="flat")
    style.map("Inline.TButton", background=[("active", accent)], foreground=[("active", bg)])
    # clam 主题对 readonly/disabled 状态硬编码了灰色 #dcdad5，会盖掉上面的 fieldbackground，
    # 于是只读输入框和下拉框变成与皮肤不匹配的灰块。这里显式映射回主题色。
    for _st in ("TEntry", "Inline.TEntry", "TCombobox", "Inline.TCombobox"):
        style.map(_st,
                  fieldbackground=[("readonly", drop), ("disabled", drop), ("!disabled", drop)],
                  foreground=[("readonly", fg), ("disabled", muted)])
    style.configure("TLabelframe", background=bg, foreground=fg)
    style.configure("TLabelframe.Label", background=bg, foreground=fg)
    style.configure("Treeview", background=drop, fieldbackground=drop, foreground=fg,
                    font=("Microsoft YaHei UI", 11), rowheight=28)
    style.configure("Treeview.Heading", background=panel, foreground=fg,
                    font=("Microsoft YaHei UI", 11, "bold"))
    style.configure("TNotebook", background=bg)
    style.configure("TNotebook.Tab", background=panel, foreground=fg,
                    font=("Microsoft YaHei UI", 11), padding=(14, 7))
    style.map("TNotebook.Tab", background=[("selected", btn)],
              foreground=[("selected", btn_fg)])
    style.configure("Muted.TLabel", background=bg, foreground=muted,
                    font=("Microsoft YaHei UI", 11))
    style.configure("TScrollbar", troughcolor=drop, background=accent, arrowcolor=fg)
    style.configure("Horizontal.TScrollbar", troughcolor=drop, background=accent, arrowcolor=fg)
    return s


def _colorref(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def _brightness(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


def blend(c1, c2, t):
    """把两个 #RRGGBB 颜色按比例混合，t=0 取 c1，t=1 取 c2。"""
    h1, h2 = c1.lstrip("#"), c2.lstrip("#")
    out = []
    for i in (0, 2, 4):
        a, b = int(h1[i:i + 2], 16), int(h2[i:i + 2], 16)
        out.append("%02X" % round(a + (b - a) * t))
    return "#" + "".join(out)


class OverlayScrollbar:
    """Edge 风格的细窄悬浮滚动条。

    覆盖在内容区最右侧 10px（正好落在区块的 10px 右边距内，不挤占版面）；
    滑块为圆角胶囊，平时淡显，悬停/滚动/拖动时加粗并亮起主题强调色；
    支持拖动滑块、点击轨道翻页、滚轮透传。
    """

    WIDTH = 10
    THUMB_IDLE = 4
    THUMB_ACTIVE = 6

    def __init__(self, master, canvas, skin, on_scroll=None):
        self.canvas = canvas
        self.on_scroll = on_scroll
        self.skin = skin
        self.lo, self.hi = 0.0, 1.0
        self.hover = False
        self.dragging = False
        self._drag_offset = 0
        self._flash_on = False
        self._flash_after = None
        self.bar = tk.Canvas(master, width=self.WIDTH, bd=0, highlightthickness=0,
                             takefocus=0, cursor="")
        self.bar.place(relx=1.0, x=-self.WIDTH, y=0, relheight=1.0)
        self._thumb = self.bar.create_line(0, 0, 0, 0, width=self.THUMB_IDLE,
                                           capstyle="round", fill=skin["muted"])
        self.bar.bind("<Configure>", lambda _e: self._redraw())
        self.bar.bind("<Enter>", self._on_enter)
        self.bar.bind("<Leave>", self._on_leave)
        self.bar.bind("<Motion>", self._on_motion)
        self.bar.bind("<ButtonPress-1>", self._on_press)
        self.bar.bind("<B1-Motion>", self._on_drag)
        self.bar.bind("<ButtonRelease-1>", self._on_release)
        self.apply_skin(skin)

    def apply_skin(self, skin):
        self.skin = skin
        self.bar.configure(bg=skin["bg"])
        self._redraw()

    def set(self, lo, hi):
        self.lo, self.hi = float(lo), float(hi)
        self._redraw()
        self._flash()
        if self.on_scroll:
            self.on_scroll()

    def _geom(self):
        h = self.bar.winfo_height()
        if h < 12:
            return None
        span = max(1e-6, self.hi - self.lo)
        if span >= 0.9999:
            return None
        # 可视范围占全文的比例 = hi-lo，滑块长度按此比例缩放
        length = max(26, min(h - 6, h * span))
        top = (self.lo / max(1e-6, 1.0 - span)) * (h - length)
        top = max(0.0, min(h - length, top))
        return top, top + length, h

    def _active(self):
        return self.hover or self.dragging or self._flash_on

    def _redraw(self):
        g = self._geom()
        x = self.WIDTH / 2.0
        if not g:
            self.bar.coords(self._thumb, 0, 0, 0, 0)
            return
        top, bottom, _h = g
        active = self._active()
        color = self.skin["accent"] if active else blend(
            self.skin["muted"], self.skin["bg"], 0.42)
        self.bar.coords(self._thumb, x, top + 3, x, bottom - 3)
        self.bar.itemconfig(self._thumb, fill=color,
                            width=self.THUMB_ACTIVE if active else self.THUMB_IDLE)

    def _flash(self):
        self._flash_on = True
        self._redraw()
        if self._flash_after:
            try:
                self.bar.after_cancel(self._flash_after)
            except Exception:
                pass
        self._flash_after = self.bar.after(900, self._end_flash)

    def _end_flash(self):
        self._flash_after = None
        self._flash_on = False
        self._redraw()

    def _on_enter(self, _e):
        self.hover = True
        self._redraw()

    def _on_leave(self, _e):
        self.hover = False
        if not self.dragging:
            self.bar.configure(cursor="")
        self._redraw()

    def _on_motion(self, e):
        g = self._geom()
        over = bool(g and g[0] - 6 <= e.y <= g[1] + 6)
        self.bar.configure(cursor="hand2" if over or self.dragging else "")

    def _on_press(self, e):
        g = self._geom()
        if not g:
            return
        top, bottom, _h = g
        if top - 6 <= e.y <= bottom + 6:
            self.dragging = True
            self._drag_offset = e.y - top
            self.bar.configure(cursor="hand2")
            self._redraw()
        elif e.y < top:
            self.canvas.yview_scroll(-3, "pages")
        else:
            self.canvas.yview_scroll(3, "pages")

    def _on_drag(self, e):
        if not self.dragging:
            return
        g = self._geom()
        if not g:
            return
        _top, _bottom, h = g
        span = max(1e-6, self.hi - self.lo)
        length = max(26, min(h - 6, h * span))
        frac = (e.y - self._drag_offset) / max(1.0, h - length)
        self.canvas.yview_moveto(max(0.0, min(1.0, frac * max(0.0, 1.0 - span))))

    def _on_release(self, _e):
        if self.dragging:
            self.dragging = False
            self.bar.configure(cursor="")
            self._redraw()

    def destroy(self):
        if self._flash_after:
            try:
                self.bar.after_cancel(self._flash_after)
            except Exception:
                pass
        try:
            self.bar.destroy()
        except Exception:
            pass


def _toplevel_hwnd(root):
    """取得带原生标题栏的顶层窗口 HWND。

    Windows 下 Tk 的 root.winfo_id() 返回的是内部 TkChild 句柄，
    DwmSetWindowAttribute 对它只会返回 E_INVALIDARG，必须取 GA_ROOT 祖先。
    """
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    u.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    u.GetAncestor.restype = wintypes.HWND
    u.GetParent.argtypes = [wintypes.HWND]
    u.GetParent.restype = wintypes.HWND
    GA_ROOT = 2
    child = int(root.winfo_id())
    top = int(u.GetAncestor(child, GA_ROOT) or 0)
    if not top:
        # 兜底：沿父链一直走到最顶层
        top = child
        for _ in range(8):
            parent = int(u.GetParent(top) or 0)
            if not parent:
                break
            top = parent
    return top or child


def apply_window_caption(root, name):
    """让 Windows 原生标题栏、边框与标题文字跟随大窗口主题色。

    Win11 22000+ 支持 DWMWA_BORDER_COLOR(34)/CAPTION_COLOR(35)/TEXT_COLOR(36)；
    旧系统或不支持时返回 None，不影响程序启动。成功返回 (标题栏色, 文字色)。
    """
    try:
        import ctypes
        from ctypes import wintypes
        s = skin(name)
        cap = s["accent"]
        text = "#122630" if _brightness(cap) >= 0.62 else "#FFFFFF"
        hwnd = _toplevel_hwnd(root)
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                              ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmSetWindowAttribute.restype = ctypes.c_long
        # 深色皮肤同步让系统最小化/最大化/关闭按钮走深色态
        dark = 1 if _brightness(s["bg"]) < 0.40 else 0
        attrs = [(20, dark), (34, _colorref(cap)),
                 (35, _colorref(cap)), (36, _colorref(text))]
        ok = False
        for attr, val in attrs:
            v = wintypes.DWORD(val)
            if dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4) == 0:
                if attr == 35:
                    ok = True
        return (cap, text) if ok else None
    except Exception:
        return None


def flat_button(parent, text, command, s, width=None):
    s = dict(s)
    s.setdefault("btn", "#37474F")
    s.setdefault("btn_fg", "#FFFFFF")
    s.setdefault("accent", "#80DEEA")
    s.setdefault("bg", "#263238")
    return tk.Button(parent, text=text, command=command, bg=s["btn"], fg=s["btn_fg"],
                     activebackground=s["accent"], activeforeground=s["bg"],
                     relief="flat", bd=0, highlightthickness=0, cursor="hand2",
                     font=("Microsoft YaHei UI", 11), width=width)


def _round_rect_points(x1, y1, x2, y2, r):
    import math
    r = max(2, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = []
    for cx, cy, a0 in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0),
                       (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
        for i in range(7):
            a = math.radians(a0 + i * 15)
            pts.extend((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


class CardFrame(tk.Canvas):
    """LocalSend 风格圆角分组卡片：浅底色 + 细边框 + 左上标题 + 内部内容区。"""

    PAD = 10
    RADIUS = 12

    def __init__(self, master, title, s, **kw):
        s = dict(s)
        s.setdefault("card", s.get("panel", "#F0F2F3"))
        s.setdefault("border", s.get("panel", "#DDE2E5"))
        super().__init__(master, bg=s["bg"], bd=0, highlightthickness=0, **kw)
        self._title = title
        self._skin = s
        self.body = tk.Frame(self, bg=s["card"], bd=0, highlightthickness=0)
        self._title_lbl = tk.Label(self, text=title, bg=s["card"], fg=s["fg"],
                                   font=("Microsoft YaHei UI", 11, "bold"), anchor="w")
        self._title_win = self.create_window(0, 0, anchor="nw", window=self._title_lbl)
        self._body_win = self.create_window(0, 0, anchor="nw", window=self.body)
        self.bind("<Configure>", self._on_configure)
        self.body.bind("<Configure>", self._on_configure)
        self.after_idle(self.relayout)

    def cget(self, key):
        if key == "text":
            return self._title
        return super().cget(key)

    def _on_configure(self, _e=None):
        self.after_idle(self.relayout)

    def apply_skin(self, s):
        s = dict(s)
        s.setdefault("card", s.get("panel", "#F0F2F3"))
        s.setdefault("border", s.get("panel", "#DDE2E5"))
        self._skin = s
        self.configure(bg=s["bg"])
        self.body.configure(bg=s["card"])
        self._title_lbl.configure(bg=s["card"], fg=s["fg"])
        self.relayout()

    def relayout(self):
        try:
            if not self.winfo_exists():
                return
            s = self._skin
            p = self.PAD
            w = max(240, self.winfo_width())
            inner_x = p + 10
            inner_w = max(120, w - inner_x - p)
            th = max(18, self._title_lbl.winfo_reqheight())
            bh = max(24, self.body.winfo_reqheight())
            h = p + th + 6 + bh + p
            self.coords(self._title_win, inner_x, p + 3)
            self.coords(self._body_win, inner_x, p + 3 + th + 4)
            self.itemconfigure(self._title_win, width=inner_w)
            self.itemconfigure(self._body_win, width=inner_w)
            self.delete("card")
            self.create_polygon(*_round_rect_points(p, p, w - p, h - p, self.RADIUS),
                                fill=s["card"], outline=s["border"], width=1,
                                smooth=True, tags="card")
            if abs(h - self.winfo_height()) > 1:
                self.configure(height=h)
        except Exception:
            pass


def pill_button(parent, text, command, s, width=92, height=30):
    """LocalSend 风格圆角胶囊按钮（浅色底 + 主题深色字）。"""
    s = dict(s)
    s.setdefault("btn", "#CFEBE6")
    s.setdefault("btn_fg", "#2F4F4A")
    s.setdefault("accent", "#9ED8D0")
    btn = tk.Canvas(parent, width=width, height=height, bg=s["card"],
                    bd=0, highlightthickness=0, cursor="hand2")
    fill = s.get("pill", s["btn"])
    btn._fill = fill
    btn._text = text
    btn._skin = dict(s)

    def _draw(hover=False):
        cs = btn._skin
        btn.delete("all")
        c = cs["accent"] if hover else btn._fill
        btn.create_polygon(*_round_rect_points(1, 1, width - 1, height - 1, height / 2),
                           fill=c, outline="", smooth=True)
        btn.create_text(width / 2, height / 2, text=btn._text,
                        fill=cs["btn_fg"], font=("Microsoft YaHei UI", 11))

    btn._draw = _draw
    btn._skin = s
    btn.bind("<Enter>", lambda _e: _draw(True))
    btn.bind("<Leave>", lambda _e: _draw(False))
    btn.bind("<Button-1>", lambda _e: command())
    btn.pack_propagate(False)
    btn.apply_skin = lambda ns: (btn.configure(bg=ns.get("card", ns["bg"])),
                                 btn._skin.update(ns), setattr(btn, "_fill", ns.get("pill", ns["btn"])),
                                 _draw(False))
    _draw(False)
    return btn
