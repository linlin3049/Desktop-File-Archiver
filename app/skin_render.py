"""程序化绘制窗口皮肤背景（原创图形，不依赖外部图片、不侵权、任意尺寸清晰）。

设计：四周固定像素的装饰贴图（爪印/花朵/电路/树叶/星星），中间为低对比浅色底，
可按需叠加极淡纹理，模拟"半透明图片"效果但绝不影响文字可读性。
"""
from PIL import Image, ImageDraw

# 主题：mid=内容区底色, panel=装饰条底色, accent=装饰主色, soft=淡纹理色, deco=装饰类型
THEMES = {
    "cat":    {"mid": "#FFF6EC", "panel": "#FFECD3", "accent": "#E28C3A", "soft": "#F7E3CB", "deco": "paw"},
    "lace":   {"mid": "#FDF5F3", "panel": "#FBE3E6", "accent": "#C9708A", "soft": "#F3DCE2", "deco": "flower"},
    "tech":   {"mid": "#122630", "panel": "#0C1B23", "accent": "#4DD0E1", "soft": "#1C3944", "deco": "circuit"},
    "forest": {"mid": "#F4FAEC", "panel": "#E4F1D3", "accent": "#5E8B3C", "soft": "#E4EFD2", "deco": "leaf"},
    "space":  {"mid": "#F7F3FC", "panel": "#EADFF5", "accent": "#7E57C2", "soft": "#EADFF2", "deco": "star"},
}

# 装饰边宽度（固定像素，不随窗口缩放）
BAND = 38


def _hex_rgba(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def _paw(d, cx, cy, r, color):
    d.ellipse([cx - r, cy - r * 0.35, cx + r, cy + r], fill=color)
    for dx, dy in ((-0.82, -0.72), (-0.3, -1.0), (0.3, -1.0), (0.82, -0.72)):
        x, y = cx + dx * r, cy + dy * r
        d.ellipse([x - r * 0.3, y - r * 0.3, x + r * 0.3, y + r * 0.3], fill=color)


def _flower(d, cx, cy, r, color):
    for k in range(5):
        ang = k * 2 * 3.1415926 / 5
        x, y = cx + r * 0.55 * __import__("math").cos(ang), cy + r * 0.55 * __import__("math").sin(ang)
        d.ellipse([x - r * 0.42, y - r * 0.42, x + r * 0.42, y + r * 0.42], fill=color)
    d.ellipse([cx - r * 0.3, cy - r * 0.3, cx + r * 0.3, cy + r * 0.3], fill=_lighten(color))


def _star(d, cx, cy, r, color):
    import math
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    d.polygon(pts, fill=color)


def _leaf(d, cx, cy, r, color):
    d.ellipse([cx - r * 0.5, cy - r, cx + r * 0.5, cy + r], fill=color)
    d.line([(cx, cy - r), (cx, cy + r)], fill=_lighten(color), width=1)


def _circuit(d, cx, cy, r, color):
    d.line([(cx - r, cy), (cx, cy), (cx, cy - r)], fill=color, width=2)
    d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=color)
    d.ellipse([cx - r - 3, cy - 3, cx - r + 3, cy + 3], fill=color)


def _lighten(color):
    r, g, b, a = color
    return (min(255, r + 60), min(255, g + 60), min(255, b + 60), a)


_DRAW = {"paw": _paw, "flower": _flower, "star": _star, "leaf": _leaf, "circuit": _circuit}


def render(name, w, h):
    """按当前窗口尺寸绘制皮肤背景，返回 RGBA PIL.Image。"""
    t = THEMES.get(name, THEMES["cat"])
    w, h = max(220, int(w)), max(240, int(h))
    mid = _hex_rgba(t["mid"])
    panel = _hex_rgba(t["panel"])
    accent = _hex_rgba(t["accent"])
    soft = _hex_rgba(t["soft"])
    img = Image.new("RGBA", (w, h), mid)
    d = ImageDraw.Draw(img)

    # 中间低对比淡纹理（点阵），模拟低透明度图片但不影响阅读
    for y in range(BAND + 10, h - BAND, 22):
        for x in range(BAND + 10, w - BAND, 22):
            d.ellipse([x, y, x + 1, y + 1], fill=soft)

    # 四边装饰底条
    d.rectangle([0, 0, w, BAND], fill=panel)
    d.rectangle([0, h - BAND, w, h], fill=panel)
    d.rectangle([0, BAND, BAND, h - BAND], fill=panel)
    d.rectangle([w - BAND, BAND, w, h - BAND], fill=panel)

    # 内细线
    d.rectangle([BAND, BAND, w - BAND, h - BAND], outline=accent, width=1)

    deco = _DRAW[t["deco"]]
    step = 46
    # 上下边装饰
    for x in range(BAND // 2, w, step):
        deco(d, x, BAND // 2, 9, accent)
        deco(d, x, h - BAND // 2, 9, accent)
    # 左右边装饰
    for y in range(BAND + step // 2, h - BAND, step):
        deco(d, BAND // 2, y, 9, accent)
        deco(d, w - BAND // 2, y, 9, accent)
    # 四角稍大的装饰
    for cx, cy in ((BAND // 2, BAND // 2), (w - BAND // 2, BAND // 2),
                   (BAND // 2, h - BAND // 2), (w - BAND // 2, h - BAND // 2)):
        deco(d, cx, cy, 13, accent)
    return img
