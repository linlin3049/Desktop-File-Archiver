"""原创透明背景贴纸生成（纯 PIL 绘制，带 alpha 通道，不侵权、任意尺寸清晰）。

每套皮肤生成一组环绕贴纸：四角大贴纸 + 边中装饰。返回带 alpha 的 RGBA 图像，
可直接转成 tk.PhotoImage 贴在窗口四周的透明留白区。
"""
import math
from PIL import Image, ImageDraw

# 每套：主色、深色描边、辅助色
THEMES = {
    "cat":    {"main": "#F5A85C", "dark": "#A9602A", "soft": "#FFE0B8", "eye": "#5A3A2A"},
    "lace":   {"main": "#E88BA8", "dark": "#A84C6A", "soft": "#FBD9E2", "eye": "#6A3A48"},
    "tech":   {"main": "#4DD0E1", "dark": "#17657A", "soft": "#B2EBF2", "eye": "#0B3540"},
    "forest": {"main": "#8CC063", "dark": "#4E7A31", "soft": "#DCEFB8", "eye": "#2E4A22"},
    "space":  {"main": "#A98BE0", "dark": "#5E42A0", "soft": "#DCCFF5", "eye": "#3B2A55"},
}

# 每套皮肤拥有的贴纸造型（corner0..3 用于四角，edge 用于边中循环）
SHAPES = {
    "cat":    ["catface", "paw", "fish", "yarn", "heart"],
    "lace":   ["rose", "flower", "bow", "leaf", "heart"],
    "tech":   ["chip", "gear", "hex", "bolt", "node"],
    "forest": ["bear", "fox", "mushroom", "leaf", "acorn"],
    "space":  ["planet", "rocket", "star", "moon", "comet"],
}


def _pil_darken(hex_color, f=0.55):
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (int(r * f), int(g * f), int(b * f), 255)


def _rgba(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def _draw_circle(d, cx, cy, r, fill, outline=None, w=3):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=outline, width=w)


def _draw(shape, d, S, t):
    """在 S×S 画布上绘制单一贴纸造型。"""
    main, dark, soft, eye = (_rgba(t["main"]), _rgba(t["dark"]),
                             _rgba(t["soft"]), _rgba(t["eye"]))
    o = dark
    c = S / 2
    u = S / 100.0  # 以百分比为单位

    def P(*pts):
        return [(c + x * u, c + y * u) for x, y in pts]

    if shape == "catface":
        # 耳朵
        d.polygon(P((-38, -18), (-30, -46), (-8, -30)), fill=main, outline=o)
        d.polygon(P((38, -18), (30, -46), (8, -30)), fill=main, outline=o)
        _draw_circle(d, c, c + 4 * u, 34 * u, main, o, 3)
        # 眼睛
        d.ellipse([c - 16*u, c - 4*u, c - 7*u, c + 6*u], fill=eye)
        d.ellipse([c + 7*u, c - 4*u, c + 16*u, c + 6*u], fill=eye)
        # 鼻子 + 嘴
        d.polygon(P((-5, 10), (5, 10), (0, 16)), fill=eye)
        d.arc([c-12*u, c+8*u, c-2*u, c+20*u], 0, 180, fill=eye, width=2)
        d.arc([c+2*u, c+8*u, c+12*u, c+20*u], 0, 180, fill=eye, width=2)
        # 胡须
        for sgn in (-1, 1):
            for dy in (-2, 6, 14):
                d.line([(c + sgn*8*u, c + 12*u), (c + sgn*34*u, c + dy*u)], fill=o, width=2)
    elif shape == "paw":
        _draw_circle(d, c, c + 8*u, 26*u, main, o, 3)
        for x, y in ((-26, -20), (-9, -32), (9, -32), (26, -20)):
            _draw_circle(d, c + x*u, c + y*u, 11*u, main, o, 2)
    elif shape == "fish":
        d.polygon(P((28, 0), (46, -16), (46, 16)), fill=main, outline=o)
        d.ellipse([c-40*u, c-22*u, c+30*u, c+22*u], fill=main, outline=o, width=3)
        d.ellipse([c-28*u, c-10*u, c-20*u, c-2*u], fill=eye)
    elif shape == "yarn":
        _draw_circle(d, c, c, 34*u, main, o, 3)
        for k in range(3):
            d.arc([c-30*u, c-30*u+k*12*u, c+30*u, c+30*u+k*12*u], 20, 160, fill=o, width=2)
        d.line([(c-6*u, c-34*u), (c+18*u, c-46*u)], fill=o, width=3)
    elif shape == "heart":
        d.polygon(P((0, 38), (-40, 2), (-40, -16), (-22, -32), (0, -16),
                    (22, -32), (40, -16), (40, 2)), fill=main, outline=o)
    elif shape == "rose":
        for k in range(6):
            a = k * 60 * math.pi / 180
            x, y = c + 18*u*math.cos(a), c + 18*u*math.sin(a)
            _draw_circle(d, x, y, 16*u, soft, o, 2)
        _draw_circle(d, c, c, 18*u, main, o, 2)
        _draw_circle(d, c, c, 8*u, soft)
    elif shape == "flower":
        for k in range(5):
            a = -math.pi/2 + k * 72 * math.pi / 180
            x, y = c + 22*u*math.cos(a), c + 22*u*math.sin(a)
            _draw_circle(d, x, y, 15*u, main, o, 2)
        _draw_circle(d, c, c, 13*u, soft, o, 2)
    elif shape == "bow":
        d.polygon(P((-6, 0), (-42, -22), (-44, 22)), fill=main, outline=o)
        d.polygon(P((6, 0), (42, -22), (44, 22)), fill=main, outline=o)
        _draw_circle(d, c, c, 9*u, soft, o, 2)
    elif shape == "leaf":
        d.ellipse([c-20*u, c-38*u, c+20*u, c+34*u], fill=main, outline=o, width=3)
        d.line([(c, c-32*u), (c, c+30*u)], fill=o, width=2)
        for k in (-1, 1):
            for yy in (-16, 0, 14):
                d.line([(c, c+yy*u), (c+k*16*u, c+(yy-10)*u)], fill=o, width=1)
    elif shape == "chip":
        d.rectangle([c-30*u, c-30*u, c+30*u, c+30*u], fill=dark, outline=o, width=3)
        d.rectangle([c-18*u, c-18*u, c+18*u, c+18*u], fill=main, outline=soft, width=2)
        for k in (-20, 0, 20):
            d.line([(c+k*u, c-30*u), (c+k*u, c-42*u)], fill=o, width=3)
            d.line([(c+k*u, c+30*u), (c+k*u, c+42*u)], fill=o, width=3)
            d.line([(c-30*u, c+k*u), (c-42*u, c+k*u)], fill=o, width=3)
            d.line([(c+30*u, c+k*u), (c+42*u, c+k*u)], fill=o, width=3)
    elif shape == "gear":
        import math as _m
        pts = []
        for k in range(16):
            a = k * _m.pi / 8
            r = 40*u if k % 2 == 0 else 30*u
            pts.append((c + r*_m.cos(a), c + r*_m.sin(a)))
        d.polygon(pts, fill=main, outline=o)
        _draw_circle(d, c, c, 14*u, soft, o, 2)
    elif shape == "hex":
        import math as _m
        pts = [(c + 40*_m.cos(k*_m.pi/3)*u, c + 40*_m.sin(k*_m.pi/3)*u) for k in range(6)]
        d.polygon(pts, fill=main, outline=o)
        d.polygon([(c + 20*_m.cos(k*_m.pi/3)*u, c + 20*_m.sin(k*_m.pi/3)*u) for k in range(6)],
                  fill=soft, outline=o)
    elif shape == "bolt":
        d.polygon(P((8, -42), (-20, 4), (-2, 4), (-10, 42), (22, -6), (4, -6)),
                  fill=main, outline=o)
    elif shape == "node":
        for x, y in ((-28, -24), (28, -20), (-22, 28), (26, 26), (0, 0)):
            _draw_circle(d, c+x*u, c+y*u, 9*u, main, o, 2)
        for a, b in (((-28,-24),(0,0)), ((28,-20),(0,0)), ((-22,28),(0,0)), ((26,26),(0,0))):
            d.line([(c+a[0]*u, c+a[1]*u), (c+b[0]*u, c+b[1]*u)], fill=dark, width=3)
    elif shape == "bear":
        _draw_circle(d, c-24*u, c-24*u, 13*u, main, o, 2)
        _draw_circle(d, c+24*u, c-24*u, 13*u, main, o, 2)
        _draw_circle(d, c, c+2*u, 32*u, main, o, 3)
        _draw_circle(d, c, c+12*u, 12*u, soft, o, 2)
        d.ellipse([c-14*u, c-6*u, c-6*u, c+2*u], fill=eye)
        d.ellipse([c+6*u, c-6*u, c+14*u, c+2*u], fill=eye)
        _draw_circle(d, c, c+8*u, 5*u, eye)
    elif shape == "fox":
        d.polygon(P((-38, -10), (-34, -42), (-8, -24)), fill=main, outline=o)
        d.polygon(P((38, -10), (34, -42), (8, -24)), fill=main, outline=o)
        d.polygon(P((-36, -14), (0, 40), (36, -14)), fill=main, outline=o)
        d.polygon(P((-20, 16), (0, 40), (20, 16)), fill=soft)
        d.ellipse([c-18*u, c-8*u, c-8*u, c], fill=eye)
        d.ellipse([c+8*u, c-8*u, c+18*u, c], fill=eye)
        _draw_circle(d, c, c+20*u, 5*u, eye)
    elif shape == "mushroom":
        d.rectangle([c-12*u, c, c+12*u, c+34*u], fill=soft, outline=o, width=3)
        d.pieslice([c-40*u, c-34*u, c+40*u, c+14*u], 180, 360, fill=main, outline=o)
        for x, y in ((-18,-12), (4,-20), (20,-8)):
            _draw_circle(d, c+x*u, c+y*u, 6*u, soft)
    elif shape == "acorn":
        d.ellipse([c-26*u, c-8*u, c+26*u, c+40*u], fill=main, outline=o, width=3)
        d.pieslice([c-30*u, c-40*u, c+30*u, c+12*u], 180, 360, fill=dark, outline=o)
        d.line([(c, c-40*u), (c, c-50*u)], fill=o, width=4)
    elif shape == "planet":
        _draw_circle(d, c, c, 30*u, main, o, 3)
        d.ellipse([c-44*u, c-12*u, c+44*u, c+12*u], outline=soft, width=5)
        d.ellipse([c-30*u, c-18*u, c-14*u, c-2*u], fill=soft)
    elif shape == "rocket":
        d.polygon(P((0, -46), (-16, 10), (16, 10)), fill=main, outline=o)
        d.polygon(P((-16, 6), (-28, 26), (-16, 22)), fill=dark, outline=o)
        d.polygon(P((16, 6), (28, 26), (16, 22)), fill=dark, outline=o)
        _draw_circle(d, c, c-14*u, 8*u, soft, o, 2)
        d.polygon(P((-8, 14), (0, 42), (8, 14)), fill=_rgba('#FF8A3D'))
    elif shape == "star":
        pts = []
        for k in range(10):
            a = -math.pi/2 + k*math.pi/5
            r = 42*u if k % 2 == 0 else 18*u
            pts.append((c + r*math.cos(a), c + r*math.sin(a)))
        d.polygon(pts, fill=main, outline=o)
    elif shape == "moon":
        d.ellipse([c-34*u, c-34*u, c+34*u, c+34*u], fill=soft, outline=o, width=3)
        d.ellipse([c-6*u, c-40*u, c+40*u, c+8*u], fill=(0, 0, 0, 0))
    elif shape == "comet":
        _draw_circle(d, c+14*u, c-12*u, 20*u, main, o, 3)
        d.polygon(P((-42, 30), (2, -4), (10, 8), (-30, 40)), fill=soft, outline=o)
    else:
        _draw_circle(d, c, c, 30*u, main, o, 3)


def make_sticker(theme, shape, size=72):
    """生成单个透明背景贴纸，返回 RGBA PIL.Image。"""
    t = THEMES.get(theme, THEMES["cat"])
    S = 200
    im = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    d = ImageDraw.Draw(im)
    _draw(shape, d, S, t)
    return im.resize((size, size), Image.LANCZOS)


def theme_shapes(theme):
    return SHAPES.get(theme, SHAPES["cat"])
