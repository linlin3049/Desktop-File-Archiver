"""桌面归档窗口：拖入即预览，逐文件指定归档文件夹，一键归档 / 一键清空。
纯色主题 + 顶栏主题图片（含项目名/按钮）+ 内部圆角控件。"""
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from . import classifier, config, db, ui_theme, skin_parts

MAGIC = "#010203"   # 透明色键：让无边框窗口四角圆角处真正透明
INSET = 7           # 内容区相对窗口内缩，露出圆角边框
_BG_CACHE = {}      # 圆角底图缓存：避免每次 Configure 重复生成全窗口大图

# 顶栏图标悬停提示：短句，避免在窄窗口里被遮盖
HEADER_TIPS = {
    "skin": "切换主题",
    "pin": "固定位置与大小",
    "collapse": "收起到悬浮球",
    "close": "关闭悬浮窗与球",
}

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_AVAILABLE = True
except Exception:
    DND_FILES = None
    TkinterDnD = None
    DND_AVAILABLE = False


def create_root():
    return TkinterDnD.Tk() if DND_AVAILABLE else tk.Tk()


class DropWindow:
    def __init__(self, master, pid, on_archived=None, on_collapse=None, on_close=None):
        self.pid = pid
        self.on_archived = on_archived
        self.on_collapse = on_collapse   # 悬浮球模式下点「收起」：窗口收起、悬浮球重现
        self.on_close = on_close         # 悬浮球模式下点×：真正关闭窗口
        self._animating = False          # 展开动画期间跳过重绘，避免逐帧生成图片造成卡顿
        self.items = []
        self.skin_name = config.skin_of(pid)
        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", bool(config.get("always_on_top", True)))
        self.win.configure(bg=MAGIC)
        try:
            self.win.attributes("-transparentcolor", MAGIC)
        except Exception:
            pass
        self._header_regions = {}
        self._build()
        self.apply_skin(self.skin_name)
        self._place_initial()
        self._apply_fixed()

    # ---------- 构建 ----------
    def _build(self):
        # 圆角底图：铺满窗口，四角透明色、中间主题色圆角矩形
        self.bg_label = tk.Label(self.win, bd=0, bg=MAGIC)
        self.bg_label.place(x=0, y=0, relwidth=1, relheight=1)

        # ---- 顶栏：紧贴窗口顶部、铺满整宽 ----
        # 图片上两角已挖成透明色，因此无边框窗口的圆角仍然保留
        self.header = tk.Label(self.win, bd=0, bg=MAGIC, cursor="fleur")
        self.header.place(x=0, y=0, relwidth=1, height=skin_parts.HEADER_H)
        self.header.bind("<Button-1>", self._header_click)
        self.header.bind("<B1-Motion>", self._drag_move)
        self.header.bind("<ButtonRelease-1>", self._save_geometry)
        self.header.bind("<Enter>", self._header_motion)
        self.header.bind("<Motion>", self._header_motion)
        self.header.bind("<Leave>", self._header_leave)
        # 透明色无边框窗口下，个别区域可能由 Toplevel 直接收到鼠标移动事件
        self.win.bind("<Motion>", self._win_motion)
        # 顶栏图标悬停提示气泡：放在小窗口内部，随窗口一起置顶，不另起顶层窗口
        self.header_tip = tk.Label(self.win, text="", bd=0, bg="#263238", fg="#FFFFFF",
                                   font=("Microsoft YaHei UI", 10), padx=8, pady=4)
        self._tip = None
        self._tip_after = None
        self._tip_key = None
        self._folder_combo = None
        self._folder_var = None
        self._folder_item = None

        # 内容区：顶栏下方，左右与底部略微内缩露出圆角边框
        self.main = tk.Frame(self.win, bd=0)
        self.main.place(x=INSET, y=skin_parts.HEADER_H, relwidth=1, relheight=1,
                        width=-2 * INSET, height=-(skin_parts.HEADER_H + INSET))

        # ---- 拖入区：圆角框 ----
        self.body = tk.Frame(self.main)
        self.body.pack(fill="both", expand=True, pady=(3, 0))
        # 初始文字兜底：图片尚未就绪时也始终可见（Label 设 image 后会自动只显示图片）
        self.drop = tk.Label(self.body, bd=0, cursor="plus",
                             text="把文件拖进来（支持批量）\n拖入后逐个指定归档文件夹",
                             font=("Microsoft YaHei UI", 11), justify="center")
        self.drop.pack(fill="x")
        self.drop.bind("<Button-1>", lambda e: self._choose_files())
        ui_theme.ToolTip(self.drop, "点击选择文件，或从桌面/资源管理器拖入")

        self.hint_lbl = tk.Label(self.body, text="双击「归档文件夹」列可逐个指定",
                                 font=("Microsoft YaHei UI", 11))
        self.hint_lbl.pack(fill="x", pady=(3, 0))

        # ---- 文件表格：圆角外框 + 每个文件行单独指定归档文件夹 ----
        self.wrap = tk.Frame(self.body)
        self.wrap.pack(fill="both", expand=True, pady=(2, 0))
        self.tree_bg = tk.Label(self.wrap, bd=0)
        self.tree_bg.place(x=0, y=0, relwidth=1, relheight=1)
        self.tree_style = f"FN{self.pid}.Treeview"
        self.tree = ttk.Treeview(self.wrap, columns=("name", "folder"), show="headings",
                                 selectmode="extended", height=6, style=self.tree_style)
        self.heading_style = f"FN{self.pid}.Treeview.Heading"
        self.scroll_style = f"FN{self.pid}.Vertical.TScrollbar"
        self.tree.heading("name", text="文件名")
        self.tree.heading("folder", text="归档文件夹")
        self.tree.column("name", width=150, anchor="w")
        self.tree.column("folder", width=120, anchor="center")
        vs = ttk.Scrollbar(self.wrap, orient="vertical", command=self.tree.yview,
                           style=self.scroll_style)
        self.tree.configure(yscrollcommand=vs.set)
        # 表格与细滚动条都放进圆角框内部，两者之间留 6px 间隙，不压边框
        self.tree.place(x=6, y=6, relwidth=1, relheight=1, width=-28, height=-12)
        vs.place(relx=1, x=-14, y=8, width=8, relheight=1, height=-16)
        self.tree.bind("<Double-1>", self._edit_folder)

        # ---- 底部圆角按钮：撤销回退 / 一键清空 / 一键归档（宽度 1:1:2）----
        footer = tk.Frame(self.body)
        footer.pack(fill="x", pady=(4, 0))
        for col, weight in ((0, 1), (1, 1), (2, 2)):
            footer.columnconfigure(col, weight=weight, uniform="fnbtn")
        self.btn_undo = tk.Label(footer, bd=0, cursor="hand2", text="撤销回退")
        self.btn_undo.grid(row=0, column=0, sticky="ew", padx=(0, 2))
        self.btn_undo.bind("<Button-1>", lambda e: self.undo_last())
        self.btn_clear = tk.Label(footer, bd=0, cursor="hand2", text="一键清空")
        self.btn_clear.grid(row=0, column=1, sticky="ew", padx=2)
        self.btn_clear.bind("<Button-1>", lambda e: self.clear())
        self.btn_archive = tk.Label(footer, bd=0, cursor="hand2", text="一键归档")
        self.btn_archive.grid(row=0, column=2, sticky="ew", padx=(2, 0))
        self.btn_archive.bind("<Button-1>", lambda e: self.archive())
        ui_theme.ToolTip(self.btn_undo, "把最近一次误归档的文件移回原来的位置（可多次撤销）")
        ui_theme.ToolTip(self.btn_clear, "清空窗口里所有待归档文件（不删除磁盘文件）")
        ui_theme.ToolTip(self.btn_archive, "按每行指定的文件夹，把所有文件移动归档")
        self._footer_btns = ((self.btn_undo, "撤销回退"), (self.btn_clear, "一键清空"),
                             (self.btn_archive, "一键归档"))
        for b in (self.btn_undo, self.btn_clear, self.btn_archive):
            b.bind("<Enter>", lambda e, x=b: self._btn_hover(x, True))
            b.bind("<Leave>", lambda e, x=b: self._btn_hover(x, False))

        # 缩放手柄用 place 叠在右下角，不占 pack 布局高度（底部不再多出一条空白）
        self.grip = tk.Label(self.win, text="◢", cursor="sizing",
                             font=("Segoe UI", 11), bg=MAGIC, fg="#888888")
        self.grip.place(relx=1, rely=1, x=-18, y=-18, width=16, height=16)
        self.grip.bind("<ButtonPress-1>", self._resize_start)
        self.grip.bind("<B1-Motion>", self._resize_move)
        ui_theme.ToolTip(self.grip, "拖动调整窗口大小（需先取消固定）")

        if DND_AVAILABLE:
            for w in (self.win, self.main, self.drop, self.tree):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)

        self.win.bind("<Configure>", self._on_configure)

    # ---------- 皮肤 / 圆角绘制 ----------
    def _paint_bg(self):
        """按窗口尺寸绘制圆角主题底图（四角透明色）"""
        if self._animating:
            return
        try:
            from PIL import Image, ImageDraw, ImageTk
            w = self.win.winfo_width()
            h = self.win.winfo_height()
            if w < 50 or h < 50:
                return
            key = (self.skin_name, w, h)
            photo = _BG_CACHE.get(key)
            if photo is None:
                if len(_BG_CACHE) >= 6:
                    _BG_CACHE.clear()
                s = ui_theme.skin(self.skin_name)
                im = Image.new("RGB", (w, h), MAGIC)
                d = ImageDraw.Draw(im)
                d.rounded_rectangle([0, 0, w - 1, h - 1], radius=18,
                                    fill=s["bg"], outline=s["accent"], width=2)
                photo = ImageTk.PhotoImage(im)
                _BG_CACHE[key] = photo
            self.bg_label.configure(image=photo)
            self.bg_label.image = photo
        except Exception:
            pass

    def _paint_header(self):
        """顶栏整条主题图片（项目名+按钮图形都在图里）"""
        if self._animating:
            return
        try:
            w = self.win.winfo_width()   # 顶栏现在铺满整个窗口宽度
            if w < 50:
                w = 340
            photo, regions = skin_parts.header(
                self.skin_name, w, config.project_name(self.pid),
                len(self.items), config.is_fixed(self.pid),
                float_mode=bool(config.get("float_enabled", True)))
            self.header.configure(image=photo)
            self.header.image = self._header_photo = photo
            self._header_regions = regions
        except Exception:
            pass

    def _paint_parts(self, retry=True):
        """内部圆角控件：拖入框、表格外框、底部按钮（按钮按 grid 实际宽度 1:1:2 绘制）"""
        if self._animating:
            return
        try:
            # 首次构建时控件可能还没完成布局，强制刷新几何信息再取宽度
            self.win.update_idletasks()
            dw = self.drop.winfo_width()
            if dw > 40:
                photo = skin_parts.drop_zone(self.skin_name, dw, 62)
                self.drop.configure(image=photo)
                self.drop.image = photo
            elif retry:
                self.win.after(60, lambda: self._paint_parts(retry=False))
            tw, th = self.wrap.winfo_width(), self.wrap.winfo_height()
            if tw > 40 and th > 40:
                photo = skin_parts.round_panel(self.skin_name, tw, th)
                self.tree_bg.configure(image=photo)
                self.tree_bg.image = photo
            for btn, text in self._footer_btns:
                bw = btn.winfo_width()
                if bw > 40:
                    img = skin_parts.round_button(self.skin_name, text, bw, 32)
                    btn.configure(image=img, text="")
                    btn.image = img
                elif retry:
                    self.win.after(60, lambda: self._paint_parts(retry=False))
        except Exception:
            pass

    def _btn_hover(self, btn, on):
        try:
            text = next((t for b, t in self._footer_btns if b is btn), "一键归档")
            img = skin_parts.round_button(self.skin_name, text, btn.winfo_width(), 32, active=on)
            btn.configure(image=img)
            btn.image = img
        except Exception:
            pass

    def _on_configure(self, event):
        if event.widget is self.win:
            # 展开动画期间跳过重绘：每帧都生成 PIL 图片是卡顿的主因，
            # 结束时统一重绘一次即可，动画本身只改 geometry。
            if self._animating:
                return
            self._paint_bg()
            self.win.after(5, lambda: (self._paint_header(), self._paint_parts()))

    def apply_skin(self, name):
        self.skin_name = name
        s = ui_theme.skin(name)
        self.main.configure(bg=s["bg"])
        self.body.configure(bg=s["bg"])
        self.hint_lbl.configure(bg=s["bg"], fg=s["muted"])
        self.grip.configure(bg=MAGIC, fg=s["accent"])
        self.win.after(10, lambda: (self._paint_bg(), self._paint_header(), self._paint_parts()))
        st = ttk.Style()
        st.configure(self.tree_style, background=s["drop"], fieldbackground=s["drop"],
                     foreground=s["fg"], rowheight=28, font=("Microsoft YaHei UI", 11))
        st.configure(self.heading_style, background=s["panel"], foreground=s["fg"],
                     font=("Microsoft YaHei UI", 11, "bold"))
        # 细滚动条：去掉箭头与旧式手柄纹理，只留主题色滑块，放在圆角框内侧
        try:
            st.layout(self.scroll_style, [
                ("Vertical.Scrollbar.trough", {
                    "children": [("Vertical.Scrollbar.thumb", {"sticky": "nswe"})],
                    "sticky": "ns"})])
        except Exception:
            pass
        st.configure(self.scroll_style, troughcolor=s["drop"], background=s["accent"],
                     bordercolor=s["drop"], lightcolor=s["drop"], darkcolor=s["drop"],
                     arrowcolor=s["fg"], gripcount=0, width=8)
        config.set_value("skin_" + self.pid, name)

    def set_title(self, text):
        """项目改名后刷新顶栏图片上的标题"""
        self.win.after(5, self._paint_header)

    def _skin_menu(self):
        m = tk.Menu(self.win, tearoff=0)
        for key, val in ui_theme.SKINS.items():
            m.add_command(label=("● " if key == self.skin_name else "   ") + val["label"],
                          command=lambda k=key: self.apply_skin(k))
        m.tk_popup(self.win.winfo_pointerx(), self.win.winfo_pointery() + 14)

    # ---------- 顶栏交互 ----------
    def _hit(self, x):
        for key, (a, b) in self._header_regions.items():
            if a <= x <= b:
                return key
        return None

    def _header_click(self, event):
        self._cancel_tip()
        self._close_folder_combo(True)
        key = self._hit(event.x)
        if key == "collapse":
            # 独立的「收起」按钮：窗口隐藏、悬浮球重现
            if self.on_collapse:
                self.on_collapse(self.pid)
            else:
                self.hide()
            return
        if key == "close":
            # X 只负责关闭/隐藏窗口，不再兼任收起
            if self.on_close:
                self.on_close(self.pid)
            else:
                self.hide()
            return
        if key == "pin":
            self.toggle_fixed(); return
        if key == "skin":
            self._skin_menu(); return
        self._dx, self._dy = event.x, event.y

    def _header_motion(self, event):
        self._update_header_tip(event.x)

    def _win_motion(self, event):
        if event.widget is self.win and 0 <= event.y < skin_parts.HEADER_H:
            self._update_header_tip(event.x)
        elif event.widget is self.win:
            self.header.configure(cursor="fleur")
            self._cancel_tip()

    def _update_header_tip(self, x):
        key = self._hit(x)
        self.header.configure(cursor="hand2" if key else "fleur")
        if self._tip_key == key and (self._tip_after or self._tip):
            return
        self._tip_key = key
        self._cancel_tip(keep_key=True)
        if HEADER_TIPS.get(key):
            self._tip_after = self.header.after(250, self._show_tip)

    def _show_tip(self):
        self._tip_after = None
        text = HEADER_TIPS.get(self._tip_key)
        if not text or not self.win.winfo_exists():
            return
        self.header_tip.configure(text=text)
        w = self.win.winfo_width()
        self.header_tip.place(x=max(12, w - 10), y=skin_parts.HEADER_H + 6, anchor="ne")
        self.header_tip.lift()
        self._tip = self.header_tip

    def _hide_tip(self):
        try:
            self.header_tip.place_forget()
        except Exception:
            pass
        self._tip = None

    def _header_leave(self, event):
        # 忽略提示出现/焦点切换引起的假 Leave：指针仍在顶栏内时不隐藏
        try:
            hx, hy = self.header.winfo_rootx(), self.header.winfo_rooty()
            if hx <= event.x_root <= hx + self.header.winfo_width() and \
               hy <= event.y_root <= hy + self.header.winfo_height():
                return
        except Exception:
            pass
        self.header.configure(cursor="fleur")
        self._cancel_tip()

    # ---------- 文件流 ----------
    def _on_drop(self, event):
        try:
            paths = self.win.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        paths = [p.strip().strip("{}") for p in paths if p.strip()]
        paths = [p for p in paths if os.path.isfile(p)]
        if paths:
            self.add_paths(paths)

    def _choose_files(self):
        paths = filedialog.askopenfilenames(title=f"添加到「{config.project_name(self.pid)}」",
                                            initialdir=os.path.expanduser("~\\Desktop"))
        if paths:
            self.add_paths(list(paths))

    def add_paths(self, paths):
        """拖入即完成分类预览（不移动文件），每个文件独立带归档文件夹"""
        try:
            decisions = classifier.analyze_paths(paths, self.pid, commit=False)
        except Exception as e:
            messagebox.showerror("分析失败", str(e)); return
        existing = {i["path"] for i in self.items}
        for d in decisions:
            if d["src"] in existing:
                continue
            self.items.append({"path": d["src"], "name": d["name"],
                               "folder": d["category"], "confidence": d["confidence"],
                               "reason": d["reason"], "is_new": False})
        self._render()

    def _close_folder_combo(self, commit=True):
        """销毁行内文件夹下拉框；归档/清空/收起/重绘前必须调用，杜绝空白选择栏残留。"""
        combo = self._folder_combo
        if combo is None:
            return
        self._folder_combo = None
        var, item = self._folder_var, self._folder_item
        self._folder_var = None
        self._folder_item = None
        if commit and var is not None and item is not None:
            val = var.get().strip().replace("\\", "").replace("/", "")[:40]
            if val:
                known = set(classifier.existing_folders(self.pid))
                item["folder"] = val
                item["is_new"] = val not in known
                item["reason"] = "手动指定" + ("（新建文件夹）" if item["is_new"] else "")
        try:
            combo.destroy()
        except Exception:
            pass

    def _edit_folder(self, event):
        """双击表格「归档文件夹」列：就地弹出下拉框，逐个文件修改目标文件夹"""
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        if self.tree.identify_column(event.x) != "#2":
            return
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        idx = int(iid)
        if idx < 0 or idx >= len(self.items):
            return
        self._close_folder_combo(True)
        self.tree.see(iid)
        box = self.tree.bbox(iid, "folder")
        if not box:
            return
        x, y, w, h = box
        item = self.items[idx]
        names = classifier.existing_folders(self.pid)
        var = tk.StringVar(value=item["folder"])
        combo = ttk.Combobox(self.tree, textvariable=var, values=names)
        combo.place(x=x, y=y, width=max(120, w), height=h)
        self._folder_combo = combo
        self._folder_var = var
        self._folder_item = item
        combo.focus_set()

        def commit(_=None):
            self._close_folder_combo(True)
            self._render()

        combo.bind("<Return>", commit)
        combo.bind("<FocusOut>", commit)
        combo.bind("<Escape>", lambda e: self._close_folder_combo(False))

    def archive(self):
        self._close_folder_combo(True)
        if not self.items:
            messagebox.showinfo("提示", "窗口里没有待归档文件")
            return
        decisions = [{"src": i["path"], "name": i["name"], "category": i["folder"],
                      "id": 0, "domain": self.pid} for i in self.items]
        done, failed, _batch = classifier.archive_decisions(decisions, self.pid, move=True)
        done_src = {r["src"] for r in done}
        self.items = [i for i in self.items if i["path"] not in done_src]
        self._render()
        msg = f"已归档 {len(done)} 项"
        if done:
            msg += "\n如归错了，点底部「撤销回退」即可移回原位置。"
        if failed:
            msg += "；失败：" + "、".join(f"{n}:{e}" for n, e in failed[:4])
        messagebox.showinfo("归档完成", msg)
        if self.on_archived:
            self.on_archived()

    def undo_last(self):
        """回退最近一次归档：把文件移回原位置。"""
        self._close_folder_combo(True)
        try:
            batch, done, failed = db.undo_last(self.pid)
        except Exception as e:
            messagebox.showerror("回退失败", str(e)); return
        if batch is None:
            messagebox.showinfo("无可回退记录",
                                "当前项目还没有可回退的归档记录。\n"
                                "只有「移动归档」的文件支持回退，复制归档不在回退范围内。")
            return
        msg = f"已回退 {len(done)} 项，移回原位置"
        if failed:
            msg += "；失败：" + "、".join(f"{n}:{e}" for n, e in failed[:4])
        messagebox.showinfo("回退完成", msg)
        if self.on_archived:
            self.on_archived()

    def clear(self):
        self._close_folder_combo(True)
        self.items = []
        self._render()

    def _render(self):
        self._close_folder_combo(True)
        for i in self.tree.get_children():
            self.tree.delete(i)
        for idx, item in enumerate(self.items):
            folder = item["folder"] + ("（新建）" if item["is_new"] else "")
            self.tree.insert("", "end", iid=str(idx), values=(item["name"], folder))
        self.hint_lbl.configure(text="双击「归档文件夹」列可逐个指定")
        self.win.after(5, self._paint_header)

    # ---------- 窗口行为 ----------
    def _place_initial(self):
        saved = (config.get("window_pos") or {}).get(self.pid)
        idx = [p["id"] for p in config.projects()].index(self.pid)
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        if saved and len(saved) >= 4 and 0 <= saved[0] < sw - 120 and 0 <= saved[1] < sh - 80:
            self.win.geometry(f"{saved[2]}x{saved[3]}+{saved[0]}+{saved[1]}")
        else:
            x = 60 + idx * 350
            if x + 340 > sw:
                x = max(20, sw - 340)
            self.win.geometry(f"340x450+{x}+110")

    def show(self):
        self.win.deiconify(); self.win.lift()

    def show_expand(self, center=None):
        """从悬浮球展开成窗口——严格按「收起」的逆向实现。

        收起（hide）只是瞬间 withdraw，窗口内容原样保留、不做任何重绘，所以干脆顺畅；
        逆向就是把窗口瞬间放到悬浮球位置、一次性显示出来，不再逐帧缩放。
        逐帧改尺寸会让 topmost + transparentcolor 窗口每帧全窗重绘，正是卡顿的根源。
        位置仍以悬浮球为锚点（左上角贴住球），视觉上就是球直接变成了窗口。
        """
        try:
            saved = (config.get("window_pos") or {}).get(self.pid)
            tw = int(saved[2]) if saved and len(saved) >= 4 and saved[2] else 340
            th = int(saved[3]) if saved and len(saved) >= 4 and saved[3] else 450
            sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
            cx, cy = center if center else (sw // 2, sh // 2)
            tx = max(8, min(int(cx) - 56, sw - tw - 8))
            ty = max(8, min(int(cy) - 16, sh - th - 8))

            self._animating = False
            self.win.attributes("-alpha", 1.0)
            self.win.geometry(f"{tw}x{th}+{tx}+{ty}")
            self.win.deiconify()
            self.win.lift()
            self.win.update_idletasks()

            # 展开后把新位置写回配置，避免下次又按旧坐标贴图
            pos = config.get("window_pos") or {}
            pos[self.pid] = [tx, ty, tw, th]
            config.set_value("window_pos", pos, save_now=False)
        except Exception:
            self._animating = False
            self.show()

    def hide(self):
        self._cancel_tip()
        self._close_folder_combo(False)
        try:
            self.win.attributes("-alpha", 1.0)
        except Exception:
            pass
        self.win.withdraw()

    def _cancel_tip(self, keep_key=False):
        """取消悬停提示的定时器并立即销毁提示条，防止窗口隐藏后黑底提示残留桌面。"""
        if getattr(self, "_tip_after", None):
            try:
                self.header.after_cancel(self._tip_after)
            except Exception:
                pass
            self._tip_after = None
        self._hide_tip()
        if not keep_key:
            self._tip_key = None

    def destroy(self):
        """彻底销毁窗口，连带清理提示条、定时器与行内下拉框。"""
        self._cancel_tip()
        self._close_folder_combo(False)
        try:
            self.win.destroy()
        except Exception:
            pass

    def set_visible(self, v):
        self.show() if v else self.hide()

    def is_visible(self):
        try:
            return self.win.winfo_ismapped()
        except Exception:
            return False

    def toggle_fixed(self):
        new = not config.is_fixed(self.pid)
        cfg = config.load()
        cfg.setdefault("fixed_projects", {})[self.pid] = new
        config.save()
        self._apply_fixed()
        self.win.after(5, self._paint_header)
        messagebox.showinfo("提示", "已固定位置与大小" if new else "已取消固定：可拖动标题栏、拖动右下角调整大小")

    def _apply_fixed(self):
        fixed = config.is_fixed(self.pid)
        if fixed:
            self.grip.place_forget()
        else:
            self.grip.place(relx=1, rely=1, x=-18, y=-18, width=16, height=16)

    def _drag_start(self, event):
        self._dx, self._dy = event.x, event.y

    def _drag_move(self, event):
        if config.is_fixed(self.pid):
            return
        x = self.win.winfo_pointerx() - self._dx
        y = self.win.winfo_pointery() - self._dy
        self.win.geometry(f"+{x}+{y}")

    def _resize_start(self, event):
        self._rw, self._rh = self.win.winfo_width(), self.win.winfo_height()
        self._rx, self._ry = event.x_root, event.y_root

    def _resize_move(self, event):
        if config.is_fixed(self.pid):
            return
        w = max(260, self._rw + event.x_root - self._rx)
        h = max(280, self._rh + event.y_root - self._ry)
        self.win.geometry(f"{w}x{h}")
        self.win.update_idletasks()
        self._paint_bg()

    def _save_geometry(self, event=None):
        try:
            geo = self.win.geometry()
            head, tail = geo.split("+", 1)
            w, h = head.split("x")
            x, y = tail.split("+")
            pos = config.get("window_pos") or {}
            pos[self.pid] = [int(x), int(y), int(w), int(h)]
            config.set_value("window_pos", pos, save_now=False)
        except Exception:
            pass
