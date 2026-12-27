"""程序化生成圆角主题素材：顶栏背景（取自生成的主题图）、圆角框、圆角按钮。
全部本地绘制，不涉及侵权；缓存 PhotoImage，调用方需保持引用。"""
import os

from PIL import Image, ImageDraw, ImageFont, ImageTk

from . import config, ui_theme

_CACHE = {}
_MAX = 24          # 只保留近期皮肤/尺寸的图片，控制常驻内存


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _font(size, bold=False):
    names = (("msyhbd.ttc", "msyh.ttc") if bold else ("msyh.ttc", "msyhbd.ttc"))
    for n in names:
        fp = os.path.join("C:/Windows/Fonts", n)
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _put(key, photo):
    if len(_CACHE) > _MAX:
        _CACHE.clear()
    _CACHE[key] = photo
    return photo


HEADER_H = 46
FONT_PX = 15          # 统一字号：15px ≈ 11pt，与 Tk 侧 "Microsoft YaHei UI", 11 一致
MAGIC_RGB = (1, 2, 3)  # 与 drop_windows.MAGIC (#010203) 对应，用于窗口圆角透明


def _cut_top_corners(im, accent, radius=18, thickness=2):
    """顶栏两角挖透明贴合窗口圆角，并补画顶部/两侧的圆角描边，
    使顶栏这一段的边框线与窗口其余边框连成完整一圈（不被图片盖断）。"""
    d = ImageDraw.Draw(im)
    w, h = im.size
    r = radius
    for y in range(r):
        for x in range(r):
            if (x - r) ** 2 + (y - r) ** 2 > r * r:
                im.putpixel((x, y), MAGIC_RGB)
        for x in range(w - r, w):
            if (x - (w - 1 - r)) ** 2 + (y - r) ** 2 > r * r:
                im.putpixel((x, y), MAGIC_RGB)
    # 描边：上边直线 + 两角圆弧 + 左右竖线，颜色与窗口底图边框一致
    d.line([(r, 0), (w - r, 0)], fill=accent, width=thickness)
    d.arc([0, 0, 2 * r, 2 * r], 180, 270, fill=accent, width=thickness)
    d.arc([w - 2 * r - 1, 0, w - 1, 2 * r], 270, 360, fill=accent, width=thickness)
    d.line([(0, r), (0, h - 1)], fill=accent, width=thickness)
    d.line([(w - 1, r), (w - 1, h - 1)], fill=accent, width=thickness)


def header(name, w, title, count, fixed, float_mode=False):
    """顶栏整条背景：使用专为顶栏比例制作的横幅图 header_bandN.png。
    三段式拉伸——左右装饰块保持原始比例不拉伸，仅中间纯色段横向拉伸，
    因此任意窗口宽度下装饰都不变形、显示完整。标题/计数/按钮画在同一张图上。
    float_mode=True 时多画一枚「收起」按钮（悬浮球模式用），X 不再兼任收起。
    返回 (PhotoImage, regions)；regions 为按钮的点击 x 区间。"""
    w = max(260, int(w))
    h = HEADER_H
    key = ("header", name, w, title, count, fixed, float_mode)
    if key in _CACHE:
        return _CACHE[key], _regions(w, float_mode)
    s = ui_theme.skin(name)
    idx = list(ui_theme.SKINS).index(name) + 1 if name in ui_theme.SKINS else 1
    band_path = config.asset_path(
        os.path.join("assets", "skins", "header_bands", "header_band%d.png" % idx))
    try:
        band = Image.open(band_path).convert("RGB")
        if band.height != h:
            band = band.resize((band.width, h), Image.LANCZOS)
        edge = min(46, band.width // 4)
        left = band.crop((0, 0, edge, h))
        mid = band.crop((edge, 0, band.width - edge, h)).resize((w - 2 * edge, h), Image.LANCZOS)
        right = band.crop((band.width - edge, 0, band.width, h))
        base = Image.new("RGB", (w, h))
        base.paste(left, (0, 0))
        base.paste(mid, (edge, 0))
        base.paste(right, (w - edge, 0))
    except Exception:
        base = Image.new("RGB", (w, h), _rgb(s["panel"]))
    d = ImageDraw.Draw(base)
    fg = _rgb(s["fg"])
    accent = _rgb(s["accent"])
    f_title = _font(FONT_PX, bold=True)
    f_small = _font(FONT_PX)

    # 标题（左，避开左端装饰块）
    title = (title or "").strip()
    btn_total = 4 if float_mode else 3
    # 标题右边界要给「N项」计数和右侧按钮留出空间，避免长项目名压到按钮上
    max_left = w - 28 * btn_total - 128
    while title and d.textlength(title, font=f_title) > max_left:
        title = title[:-1]
    d.text((52, (h - FONT_PX) / 2 - 1), title, font=f_title, fill=fg)

    # 计数（按钮左侧，右对齐）
    cnt = "%d项" % count
    rx = w - 28 * btn_total - 34
    cw = d.textlength(cnt, font=f_small)
    d.text((rx - cw, (h - FONT_PX) / 2 - 1), cnt, font=f_small, fill=fg)

    # 右上按钮图形：皮肤 / 固定 / [收起] / 关闭（位于右侧装饰块内侧，避免遮挡）
    # 悬浮球模式额外画一枚「收起」按钮（向下的箭头），X 仅作关闭，不再兼任收起。
    _draw_palette(d, w - 122, h // 2, accent, fg)
    _draw_pin(d, w - 90, h // 2, accent, fg, fixed)
    if float_mode:
        _draw_collapse(d, w - 58, h // 2, accent, fg)
        _draw_close(d, w - 28, h // 2, fg)
    else:
        _draw_close(d, w - 58, h // 2, fg)
    _cut_top_corners(base, accent)
    return _put(key, ImageTk.PhotoImage(base)), _regions(w, float_mode)


def _regions(w, float_mode=False):
    regions = {
        "skin": (w - 136, w - 108),
        "pin": (w - 104, w - 76),
    }
    if float_mode:
        regions["collapse"] = (w - 72, w - 44)
        regions["close"] = (w - 42, w - 14)
    else:
        regions["close"] = (w - 72, w - 44)
    return regions


def _draw_collapse(d, cx, cy, accent, fg):
    """收起按钮：向下的双箭头（回到悬浮球）。"""
    d.line([(cx - 7, cy - 5), (cx, cy + 1), (cx + 7, cy - 5)], fill=fg, width=3)
    d.line([(cx - 7, cy), (cx, cy + 6), (cx + 7, cy)], fill=accent, width=3)


def _draw_close(d, cx, cy, fg):
    d.line([(cx - 6, cy - 6), (cx + 6, cy + 6)], fill=fg, width=3)
    d.line([(cx + 6, cy - 6), (cx - 6, cy + 6)], fill=fg, width=3)


def _draw_pin(d, cx, cy, accent, fg, fixed):
    fill = accent if fixed else (255, 255, 255)
    d.ellipse([cx - 6, cy - 8, cx + 5, cy + 3], fill=fill, outline=fg, width=2)
    d.polygon([(cx - 1, cy + 2), (cx + 3, cy + 2), (cx + 1, cy + 9)], fill=fg)


def _draw_palette(d, cx, cy, accent, fg):
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], outline=fg, width=2)
    for dx, dy in ((-3, -3), (3, -3), (0, 3)):
        d.ellipse([cx + dx - 2, cy + dy - 2, cx + dx + 2, cy + dy + 2], fill=accent)


def drop_zone(name, w, h):
    """圆角拖入提示框（含文字），作为 Label 的 image。"""
    w, h = max(120, int(w)), max(60, int(h))
    key = ("drop", name, w, h)
    if key in _CACHE:
        return _CACHE[key]
    s = ui_theme.skin(name)
    im = Image.new("RGB", (w, h), _rgb(s["drop"]))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=14,
                        fill=_rgb(s["drop"]), outline=_rgb(s["accent"]), width=2)
    txt = "把文件拖进来（支持批量）\n拖入后逐个指定归档文件夹"
    d.multiline_text((w // 2, h // 2), txt, font=_font(FONT_PX), fill=_rgb(s["fg"]),
                     anchor="mm", align="center", spacing=5)
    return _put(key, ImageTk.PhotoImage(im))


def round_panel(name, w, h, radius=12):
    """圆角面板底图：给 Treeview 等方形控件垫圆角外框。"""
    w, h = max(80, int(w)), max(40, int(h))
    key = ("panel", name, w, h, radius)
    if key in _CACHE:
        return _CACHE[key]
    s = ui_theme.skin(name)
    im = Image.new("RGB", (w, h), _rgb(s["drop"]))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=radius,
                        fill=_rgb(s["drop"]), outline=_rgb(s["accent"]), width=2)
    return _put(key, ImageTk.PhotoImage(im))


def corner_mask(name, corner, size=16):
    """单个角的遮罩小块（角落填窗口底色、内侧透明），盖住 Treeview 直角。
    corner: tl/tr/bl/br。"""
    key = ("mask", name, corner, size)
    if key in _CACHE:
        return _CACHE[key]
    s = ui_theme.skin(name)
    rgba = (0, 0, 0, 0)
    im = Image.new("RGBA", (size, size), rgba)
    d = ImageDraw.Draw(im)
    fill = _rgb(s["bg"]) + (255,)
    # 在角上画一个实心小方块，内侧两个边角挖成圆
    d.rectangle([0, 0, size - 1, size - 1], fill=fill)
    r = size - 2
    inner = _rgb(s["drop"]) + (255,)
    if corner == "tl":
        d.pieslice([-r, -r, r, r], 0, 90, fill=inner)
    elif corner == "tr":
        d.pieslice([size - r, -r, size + r, r], 90, 180, fill=inner)
    elif corner == "bl":
        d.pieslice([-r, size - r, r, size + r], 270, 360, fill=inner)
    else:
        d.pieslice([size - r, size - r, size + r, size + r], 180, 270, fill=inner)
    return _put(key, ImageTk.PhotoImage(im))


def round_button(name, text, w, h, active=False):
    """圆角按钮图片。"""
    w, h = max(50, int(w)), max(24, int(h))
    key = ("btn", name, text, w, h, active)
    if key in _CACHE:
        return _CACHE[key]
    s = ui_theme.skin(name)
    fill = _rgb(s["accent"]) if active else _rgb(s["btn"])
    fg = _rgb(s["bg"]) if active else _rgb(s["btn_fg"])
    im = Image.new("RGB", (w, h), fill)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=(h // 2), fill=fill)
    f = _font(FONT_PX, bold=True)
    tw = d.textlength(text, font=f)
    d.text(((w - tw) / 2, (h - FONT_PX) / 2 - 1), text, font=f, fill=fg)
    return _put(key, ImageTk.PhotoImage(im))
