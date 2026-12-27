"""设置面板：左侧目录 + 右侧单页连续内容（所有增删改均在表格行内完成）"""
import os
import sys
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from . import classifier, config, db, ui_theme

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
ADD_IID = "__add__"
NEW_IID = "__row_new__"

# 内部值 → 界面中文（显示时用；存配置/数据库时仍用内部 key）
WATCH_MODE_LABEL = {"realtime": "实时监控", "timer": "定时扫描"}
WL_KIND_LABEL = {"folder": "文件夹", "file": "文件", "name": "文件名", "ext": "扩展名"}
MATCH_TYPE_LABEL = {"keyword": "关键词", "ext": "扩展名", "regex": "正则", "content": "内容"}
RULE_SOURCE_LABEL = {"user": "手动", "learned": "学习", "preset": "预设"}


def _label_of(mapping, key, default=None):
    """把内部 key 翻译成中文显示值；未知值原样返回。"""
    return mapping.get(key, default if default is not None else key)


def _key_of(mapping, label, default=None):
    """把中文显示值转回内部 key；兼容传入的已是内部 key 的情况。"""
    if label in mapping:
        return label
    return next((k for k, v in mapping.items() if v == label), default if default is not None else label)


class InlineRow:
    """在 Treeview 的某一行上叠加真实的输入框/下拉框与保存/取消按钮。

    新增：先在表格末尾插入一条空白行（在「＋ 新增…」行之前），再覆盖控件；
    修改：直接覆盖对应数据行。所有格都是可填或可下拉选择的控件。
    """

    def __init__(self, tab, tree, iid, specs, on_save, on_cancel):
        self.tab = tab
        self.tree = tree
        self.iid = iid
        self.on_save = on_save
        self.on_cancel = on_cancel
        self.widgets = {}
        self._traces = []
        for col, spec in zip(tree["columns"], specs):
            kind = spec[0]
            if kind == "entry":
                w = ttk.Entry(tree, textvariable=spec[1], style="Inline.TEntry")
            elif kind == "digit":
                vcmd = (tree.register(lambda s: s == "" or s.isdigit()), "%P")
                w = ttk.Entry(tree, textvariable=spec[1], style="Inline.TEntry",
                              validate="key", validatecommand=vcmd)
            elif kind == "combo":
                w = ttk.Combobox(tree, textvariable=spec[1], values=list(spec[2]),
                                 state="readonly" if spec[3] else "normal",
                                 style="Inline.TCombobox")
            elif kind == "path":
                # 目录只能用弹窗选，不允许手动输入
                w = ttk.Entry(tree, textvariable=spec[1], state="readonly",
                              style="Inline.TEntry", cursor="hand2")
                w.bind("<Button-1>", lambda _e, var=spec[1], bk=spec[2]: self._browse(var, bk))
            elif kind == "auto":
                w = self._make_auto(col, spec[1], spec[2])
            elif kind == "save":
                w = ttk.Button(tree, text="保存", command=on_save, style="Inline.TButton")
            elif kind == "cancel":
                w = ttk.Button(tree, text="取消", command=on_cancel, style="Inline.TButton")
            else:
                w = ttk.Label(tree, text=str(spec[1]))
            self.widgets[col] = w
            if kind in ("entry", "digit", "combo", "path", "auto"):
                w.bind("<Return>", lambda _e: on_save())
                w.bind("<Escape>", lambda _e: on_cancel())
        self.place()
        tab._bind_all_wheels()

    def _make_auto(self, col, var, kind_var):
        """白名单的值格：文件夹/文件用只读弹窗选择，文件名/扩展名可手动输入。"""
        self._auto_cols = [(col, var, kind_var)]
        if not getattr(self, "_auto_trace_added", False):
            tid = kind_var.trace_add("write", lambda *_: self._refresh_auto_cols())
            self._traces.append((kind_var, tid))
            self._auto_trace_added = True
        key = _key_of(WL_KIND_LABEL, kind_var.get())
        if key in ("folder", "file"):
            w = ttk.Entry(self.tree, textvariable=var, state="readonly",
                          style="Inline.TEntry", cursor="hand2")
            w.bind("<Button-1>", lambda _e: self.tab._browse_whitelist(var))
        else:
            w = ttk.Entry(self.tree, textvariable=var, style="Inline.TEntry")
        return w

    def _refresh_auto_cols(self):
        for col, var, kind_var in getattr(self, "_auto_cols", []):
            old = self.widgets.get(col)
            if old:
                old.destroy()
            w = self._make_auto(col, var, kind_var)
            w.bind("<Return>", lambda _e: self.on_save())
            w.bind("<Escape>", lambda _e: self.on_cancel())
            self.widgets[col] = w
        self.place()
        self.tab._bind_all_wheels()

    def _browse(self, var, kind):
        if kind == "auto":
            self.tab._browse_whitelist(var)
            return
        if kind == "file":
            p = filedialog.askopenfilename(initialdir=os.path.expanduser("~"))
        else:
            p = filedialog.askdirectory(initialdir=os.path.expanduser("~"))
        if p:
            var.set(p)

    def place(self):
        """根据 Treeview 单元格实时坐标摆放控件；行滚出视口时暂时隐藏。"""
        if not self.widgets:
            return
        try:
            if not self.tree.exists(self.iid):
                return
        except Exception:
            return
        for col, w in self.widgets.items():
            try:
                b = self.tree.bbox(self.iid, col)
            except Exception:
                b = None
            if not b:
                w.place_forget()
            else:
                x, y, cw, ch = b
                w.place(in_=self.tree, x=x + 1, y=y + 1,
                        width=max(8, cw - 2), height=max(8, ch - 2))

    def winfo_ismapped(self):
        try:
            return bool(self.widgets) and any(w.winfo_ismapped() for w in self.widgets.values())
        except Exception:
            return False

    def destroy(self):
        for var, tid in getattr(self, "_traces", []):
            try:
                var.trace_remove("write", tid)
            except Exception:
                pass
        self._traces = []
        for w in self.widgets.values():
            try:
                w.destroy()
            except Exception:
                pass
        self.widgets.clear()


RUN_VALUE = "桌面文件归档助手"
LEGACY_RUN_VALUE = "FileNest"


def set_autostart(enabled):
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_WRITE)
    try:
        if enabled:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}"'
            else:
                script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
                cmd = f'"{sys.executable}" "{script}"'
            winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, cmd)
        else:
            for name in (RUN_VALUE, LEGACY_RUN_VALUE):
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
        if enabled:
            # 清理旧名称的开机启动项，避免改名后留下失效的旧 exe 路径
            try:
                winreg.DeleteValue(key, LEGACY_RUN_VALUE)
            except FileNotFoundError:
                pass
        config.set_value("autostart", bool(enabled))
        return True
    except Exception as e:
        messagebox.showerror("开机自启设置失败", str(e))
        return False
    finally:
        winreg.CloseKey(key)


def autostart_enabled():
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ)
        try:
            winreg.QueryValueEx(key, RUN_VALUE)
            return True
        except FileNotFoundError:
            winreg.QueryValueEx(key, LEGACY_RUN_VALUE)
            return True
        finally:
            winreg.CloseKey(key)
    except Exception:
        return False


class SettingsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self._build()

    def _scroll_tab(self, nb):
        """创建唯一的连续滚动画布，返回 (外层容器, 内容 Frame)。"""
        skin = ui_theme.skin(config.get("main_skin", "cat"))
        outer = ttk.Frame(nb)
        canvas = tk.Canvas(outer, bd=0, highlightthickness=0, bg=skin["bg"])
        inner = ttk.Frame(canvas)
        self._canvases.append(canvas)
        self._scroll_canvas = canvas
        self._scroll_inner = inner
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        def _on_inner_cfg(_e):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_cfg(e):
            canvas.itemconfig(win_id, width=e.width)

        def _after_scroll():
            self._sync_nav_by_scroll()
            self._reposition_inline()

        def _wheel(e):
            return self._canvas_wheel(e, _after_scroll)

        def _bind_wheel(w):
            if w in self._tree_overlays:
                w.bind("<MouseWheel>", lambda e, t=w: self._tree_wheel(t, e), add="+")
                return
            w.bind("<MouseWheel>", _wheel, add="+")
            for ch in w.winfo_children():
                _bind_wheel(ch)

        inner.bind("<Configure>", _on_inner_cfg)
        canvas.bind("<Configure>", _on_canvas_cfg)
        canvas.bind("<MouseWheel>", _wheel, add="+")
        self._wheel_targets.append((inner, _bind_wheel))
        canvas.pack(fill="both", expand=True)
        # Edge 风格细窄悬浮滚动条：覆盖在最右侧边距内，不挤占版面
        overlay = ui_theme.OverlayScrollbar(outer, canvas, skin, on_scroll=_after_scroll)
        overlay.bar.bind("<MouseWheel>", _wheel, add="+")
        overlay.bar.tk.call("raise", overlay.bar._w)
        self._overlay_scrollbars.append(overlay)
        self._scroll_vsb = None  # 兼容旧脚本引用（已不再使用系统标准滚动条）
        canvas.configure(yscrollcommand=overlay.set)
        return outer, inner

    def _bind_all_wheels(self):
        """递归给单页内容区的所有子控件绑定滚轮，鼠标停在任意区块都能滚动。"""
        for inner, binder in self._wheel_targets:
            binder(inner)

    def _canvas_wheel(self, e, after=None):
        step = -1 if e.delta > 0 else 1
        n = max(1, abs(e.delta) // 120)
        if self._canvases:
            self._canvases[0].yview_scroll(step * n, "units")
        if after:
            after()
        self._sync_nav_by_scroll()
        self._reposition_inline()
        return "break"

    def _tree_wheel(self, tree, e):
        """表格框内滚轮：先滚动本表格，到顶/到底后再把滚轮交还外层画布。"""
        lo, hi = tree.yview()
        step = -1 if e.delta > 0 else 1
        n = max(1, abs(e.delta) // 120)
        if (step < 0 and lo <= 1e-4) or (step > 0 and hi >= 1 - 1e-4):
            return self._canvas_wheel(e)
        tree.yview_scroll(step * n, "units")
        self._reposition_inline()
        return "break"

    def _attach_tree_scroll(self, tree):
        """给表格框加 Edge 风格细窄悬浮滚动条（框内最右侧，不挤占列宽）。"""
        skin = ui_theme.skin(config.get("main_skin", "cat"))
        overlay = ui_theme.OverlayScrollbar(tree.master, tree, skin,
                                            on_scroll=self._reposition_inline)
        overlay.bar.bind("<MouseWheel>",
                         lambda e, t=tree: self._tree_wheel(t, e), add="+")
        overlay.bar.tk.call("raise", overlay.bar._w)
        self._overlay_scrollbars.append(overlay)
        self._tree_overlays[tree] = overlay
        tree.configure(yscrollcommand=overlay.set)

    def apply_theme_bg(self):
        """换肤后同步滚动画布、左侧目录与表格新增行配色。"""
        skin = ui_theme.skin(config.get("main_skin", "cat"))
        for c in self._canvases:
            try:
                c.configure(bg=skin["bg"])
            except Exception:
                pass
        for sec in getattr(self, "_sections", {}).values():
            card = sec.get("widget")
            if hasattr(card, "apply_skin"):
                try:
                    card.apply_skin(skin)
                except Exception:
                    pass
        for p in getattr(self, "_about_pills", []):
            try:
                p.apply_skin(skin)
            except Exception:
                pass
        for sb in getattr(self, "_overlay_scrollbars", []):
            try:
                sb.apply_skin(skin)
            except Exception:
                pass
        for tree in getattr(self, "_action_trees", []):
            try:
                tree.tag_configure("addrow", foreground=skin["accent"])
            except Exception:
                pass
        if getattr(self, "_nav_items", None):
            try:
                self._nav_container.configure(bg=skin["bg"])
                self._nav_side.configure(bg=skin["bg"])
                self._nav_sep.configure(bg=skin["panel"])
                self._nav_title.configure(bg=skin["bg"], fg=skin["fg"])
                self._highlight_nav(self._active_nav)
            except Exception:
                pass
        for w, color_key in getattr(self, "_about_widgets", []):
            try:
                if color_key == "bg":
                    w.configure(bg=skin.get("card", skin["bg"]))
                else:
                    w.configure(bg=skin.get("card", skin["bg"]), fg=skin[color_key])
            except Exception:
                pass
        for tree in self._tree_specs:
            try:
                self._fit_columns(tree)
            except Exception:
                pass
        self._reposition_inline()

    # 左侧目录项（顺序即右侧页面从上到下的顺序；括号内解释只在右侧标题显示）
    SECTIONS = (
        ("projects",  "归档项目"),
        ("window",    "主题设置"),
        ("float",     "悬浮窗设置"),
        ("autostart", "开机自启动"),
        ("watch",     "自动归类"),
        ("rules",     "分类规则"),
        ("whitelist", "白名单"),
        ("about",     "关于"),
    )

    def _build(self):
        """左侧目录 + 右侧单页连续内容：点击目录滚动定位到对应区块。"""
        self._canvases = []
        self._overlay_scrollbars = []
        self._tree_overlays = {}
        self._wheel_targets = []
        self._nav_items = {}
        self._sections = {}
        self._action_trees = []
        self._tree_specs = {}
        self._about_widgets = []
        self._inline = {}
        self._active_nav = self.SECTIONS[0][0]
        s = ui_theme.skin(config.get("main_skin", "cat"))

        self._nav_container = tk.Frame(self, bd=0, highlightthickness=0, bg=s["bg"])
        self._nav_container.pack(fill="both", expand=True)

        self._nav_side = tk.Frame(self._nav_container, bg=s["bg"], width=184)
        self._nav_side.pack(side="left", fill="y")
        self._nav_side.pack_propagate(False)
        self._nav_title = tk.Label(self._nav_side, text="设置", bg=s["bg"], fg=s["fg"],
                                   font=("Microsoft YaHei UI", 16, "bold"))
        self._nav_title.pack(anchor="w", padx=20, pady=(18, 12))

        self._nav_sep = tk.Frame(self._nav_container, bg=s["panel"], width=1)
        self._nav_sep.pack(side="left", fill="y")

        content = tk.Frame(self._nav_container, bg=s["bg"])
        content.pack(side="right", fill="both", expand=True)

        outer, self.tab_all = self._scroll_tab(content)
        outer.pack(fill="both", expand=True)
        self.tab_basic = self.tab_all  # 兼容旧脚本引用
        self._content_outer = outer

        for key, title in self.SECTIONS:
            row = tk.Frame(self._nav_side, bg=s["bg"], cursor="hand2")
            row.pack(fill="x", padx=8, pady=2)
            bar = tk.Frame(row, width=4, bg=s["bg"])
            bar.pack(side="left", fill="y")
            lbl = tk.Label(row, text=title, bg=s["bg"], fg=s["fg"],
                           font=("Microsoft YaHei UI", 11), anchor="w", cursor="hand2")
            lbl.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=7)
            self._nav_items[key] = {"row": row, "bar": bar, "lbl": lbl, "title": title}
            for w in (row, lbl):
                w.bind("<Button-1>", lambda _e, k=key: self._goto_section(k))
                w.bind("<Enter>", lambda _e, k=key: self._nav_hover(k, True))
                w.bind("<Leave>", lambda _e, k=key: self._nav_hover(k, False))

        self._basic(); self._logic(); self._whitelist(); self._about()
        self.refresh_all()
        self._highlight_nav(self._active_nav)
        self._bind_all_wheels()

    def _section(self, key, title):
        """在唯一内容页中创建一个 LocalSend 风格圆角卡片区块，并登记目录锚点。"""
        s = ui_theme.skin(config.get("main_skin", "cat"))
        box = ui_theme.CardFrame(self.tab_all, title, s)
        box.pack(fill="x", padx=14, pady=(10, 4))
        self._sections[key] = {"widget": box, "title": title}
        return box.body

    def _nav_hover(self, key, inside):
        if key != self._active_nav:
            s = ui_theme.skin(config.get("main_skin", "cat"))
            bg = s["panel"] if inside else s["bg"]
            item = self._nav_items[key]
            item["row"].configure(bg=bg)
            item["lbl"].configure(bg=bg)

    def _highlight_nav(self, key):
        """只更新左侧目录选中样式：选中的分类字号变大加粗。"""
        self._active_nav = key
        s = ui_theme.skin(config.get("main_skin", "cat"))
        for k, item in self._nav_items.items():
            active = (k == key)
            bg = s["panel"] if active else s["bg"]
            item["row"].configure(bg=bg)
            item["bar"].configure(bg=s["accent"] if active else bg)
            item["lbl"].configure(
                bg=bg, fg=s["accent"] if active else s["fg"],
                font=("Microsoft YaHei UI", 14 if active else 11,
                      "bold" if active else "normal"))

    def _goto_section(self, key):
        """点击目录项：滚动单页内容到对应区块顶部，并放大该目录项。"""
        self._highlight_nav(key)
        canvas = self._scroll_canvas
        box = self._sections.get(key, {}).get("widget")
        if box is None:
            return
        canvas.update_idletasks()
        total = max(1, (canvas.bbox("all") or (0, 0, 0, 1))[3])
        view = max(1, canvas.winfo_height())
        top = max(0, min(box.winfo_y() - 6, max(0, total - view)))
        # 程序性滚动的 yscrollcommand 会排队到 idle 再触发同步高亮，
        # 锁定到 idle 队列末尾解锁，避免抢走本次点击项的高亮
        self._nav_lock = True
        try:
            canvas.yview_moveto(top / total)
        finally:
            self.after_idle(self._unlock_nav)

    def _unlock_nav(self):
        self._nav_lock = False

    def _sync_nav_by_scroll(self):
        """用户滚轮/拖动滚动条时，目录高亮跟随当前可见的区块。"""
        if getattr(self, "_nav_lock", False):
            return
        if not getattr(self, "_sections", None) or not getattr(self, "_nav_items", None):
            return
        canvas = self._scroll_canvas
        try:
            total = max(1, (canvas.bbox("all") or (0, 0, 0, 1))[3])
            top = float(canvas.yview()[0]) * total
        except Exception:
            return
        current = None
        for key, _title in self.SECTIONS:
            w = self._sections[key]["widget"]
            if w.winfo_ismapped() and w.winfo_y() <= top + 42:
                current = key
        if current and current != self._active_nav:
            self._highlight_nav(current)

    def _setup_columns(self, tree, specs):
        """统一登记表格列；窗口缩放时按比例重算列宽，避免右侧操作列被裁掉。

        specs: ((col, 表头, 基准宽/权重, 最小宽, 是否固定列), ...)
        """
        self._tree_specs[tree] = specs
        for col, title, base, minw, fixed in specs:
            tree.heading(col, text=title)
            tree.column(col, width=base, minwidth=48 if fixed else minw,
                        stretch=False, anchor="center" if fixed else "w")
        tree.bind("<Configure>", lambda _e: self._fit_columns(tree), add="+")
        self._fit_columns(tree)
        self._attach_tree_scroll(tree)

    def _fit_columns(self, tree):
        """按 Treeview 当前实际宽度分配列宽：修改/删除固定，其余列按比例伸缩。"""
        specs = self._tree_specs.get(tree)
        if not specs or getattr(self, "_fitting_cols", False):
            return
        avail = tree.winfo_width()
        if avail < 120:
            return
        self._fitting_cols = True
        try:
            fixed_w = sum(s[2] for s in specs if s[4])
            flex = [s for s in specs if not s[4]]
            room = max(80, avail - fixed_w - 4)
            bases = sum(s[2] for s in flex) or 1
            widths = {s[0]: max(s[3], int(room * s[2] / bases)) for s in flex}
            total = sum(widths.values())
            if total > room:
                for col in widths:
                    widths[col] = max(32, int(widths[col] * room / total))
            for col, _t, base, _minw, fixed in specs:
                tree.column(col, width=base if fixed else widths[col])
            self._reposition_inline()
        finally:
            self._fitting_cols = False

    def _refresh_scrollregion(self):
        try:
            self._scroll_canvas.update_idletasks()
            for sec in getattr(self, "_sections", {}).values():
                card = sec.get("widget")
                if hasattr(card, "relayout"):
                    card.relayout()
            self._scroll_canvas.update_idletasks()
            self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all"))
            for sb in getattr(self, "_overlay_scrollbars", []):
                sb._redraw()
        except Exception:
            pass

    def _reposition_inline(self):
        """画布或表格尺寸变化时重新对齐行内编辑控件。"""
        for row in list(getattr(self, "_inline", {}).values()):
            try:
                row.place()
            except Exception:
                pass

    def _insert_add_row(self, tree, text):
        """表格末行放一条「＋ 新增…」行，点击即生成空白可编辑行。"""
        cols = tree["columns"]
        values = [text] + [""] * (len(cols) - 1)
        tree.tag_configure("addrow",
                           foreground=ui_theme.skin(config.get("main_skin", "cat"))["accent"])
        if tree.exists(ADD_IID):
            tree.delete(ADD_IID)
        tree.insert("", "end", iid=ADD_IID, values=values, tags=("addrow",))
        if tree not in self._action_trees:
            self._action_trees.append(tree)

    def _bind_table_actions(self, tree, edit_col, del_col, on_add, on_edit, on_delete):
        """表格内操作：新增行触发 on_add；数据行「修改」「删除」列触发对应回调。"""
        def _click(event):
            if tree.identify_region(event.x, event.y) != "cell":
                return
            iid = tree.identify_row(event.y)
            if not iid:
                return
            if iid == ADD_IID:
                on_add()
                return
            col = tree.identify_column(event.x)
            if col == edit_col:
                on_edit(iid)
            elif col == del_col:
                on_delete(iid)
        tree.bind("<Button-1>", _click, add="+")
        tree.bind("<Configure>", lambda _e: self._reposition_inline(), add="+")

    def _start_inline(self, tree, iid, specs, on_save, on_cancel):
        """在指定行上打开行内编辑（每个数据格都是输入框或下拉框）。"""
        old = self._inline.pop(tree, None)
        if old:
            old.destroy()
        try:
            if tree.exists(iid):
                tree.see(iid)
                tree.update_idletasks()
        except Exception:
            pass
        row = InlineRow(self, tree, iid, specs, on_save, on_cancel)
        self._inline[tree] = row
        self._refresh_scrollregion()
        return row

    def _close_inline(self, tree):
        row = self._inline.pop(tree, None)
        if row:
            row.destroy()
        try:
            if tree.exists(NEW_IID):
                tree.delete(NEW_IID)
        except Exception:
            pass

    def _insert_new_row(self, tree):
        """在「＋ 新增…」行之前插入一条全空白行，供行内填写。"""
        self._close_inline(tree)
        cols = tree["columns"]
        if tree.exists(ADD_IID):
            tree.detach(ADD_IID)
        tree.insert("", "end", iid=NEW_IID, values=[""] * len(cols))
        if tree.exists(ADD_IID):
            tree.reattach(ADD_IID, "", "end")
        # 规则较多时新增行可能超出 Treeview 可见高度，自动滚到该行
        tree.see(NEW_IID)
        tree.update_idletasks()
        return NEW_IID

    def _browse(self, var):
        p = filedialog.askdirectory(initialdir=var.get() or os.path.expanduser("~"))
        if p:
            var.set(p)

    def _browse_whitelist(self, var):
        kind = _key_of(WL_KIND_LABEL, self.wl_kind.get())
        if kind == "folder":
            p = filedialog.askdirectory(initialdir=os.path.expanduser("~"))
        elif kind == "file":
            p = filedialog.askopenfilename(initialdir=os.path.expanduser("~"))
        else:
            return
        if p:
            var.set(p)

    def _project_options(self):
        """多项目时所有项目选择器都带「全局」；只有一个项目时不显示全局。"""
        names = [p["name"] for p in config.projects()]
        return (["全局"] + names) if len(names) > 1 else names

    def _pid_by_name(self, name):
        if name == "全局":
            return ""
        for p in config.projects():
            if p["name"] == name:
                return p["id"]
        return config.projects()[0]["id"] if config.projects() else "work"

    # ==================== 归档项目 / 主题设置 / 悬浮窗设置 / 开机自启动 / 自动归类 ====================
    def _basic(self):
        box = self._section("projects", "归档项目")
        self.proj_tree = ttk.Treeview(box, columns=("name", "root", "edit", "del"),
                                      show="headings", height=4)
        self._setup_columns(self.proj_tree, (
            ("name", "项目名称", 150, 90, False), ("root", "归档根目录", 430, 160, False),
            ("edit", "修改", 54, 48, True), ("del", "删除", 54, 48, True)))
        self.proj_tree.pack(fill="x", padx=(8, 12), pady=6)
        self._bind_table_actions(self.proj_tree, "#3", "#4",
                                 lambda: self._proj_open_editor(None),
                                 lambda iid: self._proj_open_editor(iid),
                                 lambda iid: self._proj_delete(iid))
        self.pe_name = tk.StringVar()
        self.pe_root = tk.StringVar()
        self.proj_edit_id = None
        self.proj_editor = None  # 兼容旧脚本：实际是表格行内控件 InlineRow

        win = self._section("window", "主题设置")
        row = ttk.Frame(win); row.pack(fill="x", padx=8, pady=6)
        # 悬浮窗主题与选择项目紧邻靠左排布
        ttk.Label(row, text="悬浮窗主题：").pack(side="left")
        self.skin_var = tk.StringVar()
        ttk.Combobox(row, textvariable=self.skin_var,
                     values=[ui_theme.SKINS[k]["label"] for k in ui_theme.SKINS],
                     state="readonly", width=14).pack(side="left")
        ttk.Label(row, text="选择项目：").pack(side="left", padx=(14, 4))
        self.win_project = tk.StringVar()
        self.win_combo = ttk.Combobox(row, textvariable=self.win_project, state="readonly", width=18)
        self.win_combo.pack(side="left")
        self.win_combo.bind("<<ComboboxSelected>>", lambda e: self.load_window_settings())
        ttk.Button(row, text="应用窗口设置", command=self.apply_window_settings).pack(side="left", padx=8)

        row3 = ttk.Frame(win); row3.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Label(row3, text="大窗口主题：").pack(side="left")
        self.main_skin_var = tk.StringVar()
        ttk.Combobox(row3, textvariable=self.main_skin_var,
                     values=[ui_theme.SKINS[k]["label"] for k in ui_theme.SKINS],
                     state="readonly", width=16).pack(side="left")
        ttk.Button(row3, text="应用主界面主题", command=self.apply_main_skin).pack(side="left", padx=8)

        flt = self._section("float", "悬浮窗设置")
        fr = ttk.Frame(flt); fr.pack(fill="x", padx=8, pady=6)
        self.v_show = tk.BooleanVar(value=True)
        self.v_fixed = tk.BooleanVar(value=True)
        self.v_top = tk.BooleanVar(value=config.get("always_on_top", True))
        ttk.Checkbutton(fr, text="显示此窗口", variable=self.v_show).pack(side="left", padx=6)
        ttk.Checkbutton(fr, text="固定位置与大小（取消后可拖动、可拉伸）",
                        variable=self.v_fixed).pack(side="left", padx=6)
        ttk.Checkbutton(fr, text="窗口始终置顶", variable=self.v_top).pack(side="left", padx=6)

        auto = self._section("autostart", "开机自启动")
        self.v_auto = tk.BooleanVar(value=autostart_enabled())
        ttk.Checkbutton(auto, text="开机自动运行桌面文件归档助手", variable=self.v_auto,
                        command=lambda: set_autostart(self.v_auto.get())).pack(anchor="w", padx=10, pady=8)

        # ---- 自动归类：默认关闭，开启后才显示表格 ----
        watch = self._section("watch", "自动归类")
        self.v_watch = tk.BooleanVar(value=bool(config.get("auto_classify_enabled", False)))
        ttk.Checkbutton(watch, text="启用自动归类", variable=self.v_watch,
                        command=self._toggle_watch).pack(anchor="w", padx=10, pady=6)
        self.watch_body = ttk.Frame(watch)
        if self.v_watch.get():
            self.watch_body.pack(fill="x")

        wt = ttk.Frame(self.watch_body); wt.pack(fill="x", padx=8, pady=(0, 6))
        self.watch_tree = ttk.Treeview(wt, columns=("path", "project", "mode", "interval", "edit", "del"),
                                       show="headings", height=5)
        self._setup_columns(self.watch_tree, (
            ("path", "需归类文件夹", 300, 120, False), ("project", "归入项目", 100, 70, False),
            ("mode", "模式", 90, 68, False), ("interval", "扫描周期（分钟）", 130, 92, False),
            ("edit", "修改", 54, 48, True), ("del", "删除", 54, 48, True)))
        self.watch_tree.pack(fill="both", expand=True, padx=(0, 10))
        self._bind_table_actions(self.watch_tree, "#5", "#6",
                                 lambda: self._watch_open_editor(None),
                                 lambda iid: self._watch_open_editor(int(iid)),
                                 lambda iid: self._watch_delete(int(iid)))

        self.we_path = tk.StringVar()
        self.we_project = tk.StringVar()
        self.we_mode = tk.StringVar()
        self.we_interval = tk.StringVar()
        self.watch_edit_idx = None
        self.watch_editor = None

    # ---------- 归档项目操作 ----------
    def _proj_open_editor(self, pid=None):
        p = config.project(pid) if pid else None
        self.proj_edit_id = pid
        self.pe_name.set(p["name"] if p else "")
        self.pe_root.set(p["root"] if p else "")
        iid = str(pid) if p else self._insert_new_row(self.proj_tree)
        specs = [("entry", self.pe_name), ("path", self.pe_root, "dir"),
                 ("save",), ("cancel",)]
        self.proj_editor = self._start_inline(
            self.proj_tree, iid, specs, self._proj_save,
            lambda: self._proj_cancel(pid))

    def _proj_cancel(self, pid=None):
        self._close_inline(self.proj_tree)
        self.proj_edit_id = None
        self.proj_editor = None
        if pid is not None:
            self.refresh_all()

    def _proj_save(self):
        name = self.pe_name.get().strip()
        root = self.pe_root.get().strip()
        if not name:
            messagebox.showwarning("提示", "请填写项目名称"); return
        if root:
            if not os.path.isdir(root):
                try:
                    os.makedirs(root, exist_ok=True)
                except Exception as e:
                    messagebox.showwarning("提示", "无法创建归档根目录：" + str(e)); return
            root = os.path.abspath(root)
        if self.proj_edit_id is None:
            pid = config.add_project(name, root=root or None)
            actual = config.domain_root(pid)
            if os.path.isdir(actual) and os.listdir(actual):
                classifier.adopt_project_root(pid, actual)
        else:
            pid = self.proj_edit_id
            old_root = config.domain_root(pid) or ""
            config.rename_project(pid, name)
            if root and os.path.normcase(root) != os.path.normcase(os.path.abspath(old_root)):
                if os.path.isdir(root) and any(os.path.isdir(os.path.join(root, x))
                                               for x in os.listdir(root)):
                    classifier.adopt_project_root(pid, root)
                else:
                    config.set_project_root(pid, root)
                    db.delete_folders(pid)
        self._close_inline(self.proj_tree)
        self.proj_edit_id = None
        self.proj_editor = None
        self.app.refresh_badges()
        self.refresh_all()

    def _proj_delete(self, pid):
        if config.remove_project(pid):
            if self.proj_edit_id == pid:
                self._close_inline(self.proj_tree)
                self.proj_edit_id = None
                self.proj_editor = None
            self.app.refresh_badges()
            self.refresh_all()

    def delete_project(self):
        """兼容旧调用：删除当前表格选中的项目。"""
        sel = self.proj_tree.selection()
        if sel and sel[0] != ADD_IID:
            self._proj_delete(sel[0])

    # ---------- 自动归类操作 ----------
    def _toggle_watch(self):
        enabled = self.v_watch.get()
        config.set_value("auto_classify_enabled", enabled)
        if enabled:
            self.watch_body.pack(fill="x")
            self.refresh_watch()
            self.watch_body.update_idletasks()
            self._fit_columns(self.watch_tree)
        else:
            self.watch_body.pack_forget()
            self._close_inline(self.watch_tree)
            self.watch_editor = None
        self._refresh_scrollregion()
        self.app.restart_watcher()

    def add_watch(self):
        """兼容旧调用：点表格新增行生成空白可编辑行。"""
        self._watch_open_editor(None)

    def _watch_open_editor(self, idx=None):
        tasks = config.get("watch_tasks", [])
        t = tasks[idx] if idx is not None and 0 <= idx < len(tasks) else None
        self.watch_edit_idx = idx
        opts = self._project_options()
        self.we_path.set(t.get("path", "") if t else "")
        self.we_project.set(("全局" if not t.get("project")
                             else config.project_name(t.get("project"))) if t
                            else (opts[0] if opts else ""))
        self.we_mode.set(_label_of(WATCH_MODE_LABEL, t.get("mode", "realtime") if t else ""))
        self.we_interval.set(str(t.get("interval", "")) if t else "")
        iid = str(idx) if t else self._insert_new_row(self.watch_tree)
        specs = [("path", self.we_path, "dir"),
                 ("combo", self.we_project, opts, True),
                 ("combo", self.we_mode, list(WATCH_MODE_LABEL.values()), True),
                 ("digit", self.we_interval),
                 ("save",), ("cancel",)]
        self.watch_editor = self._start_inline(
            self.watch_tree, iid, specs, self._watch_save,
            lambda: self._watch_cancel(idx))

    def _watch_cancel(self, idx=None):
        self._close_inline(self.watch_tree)
        self.watch_edit_idx = None
        self.watch_editor = None
        if idx is not None:
            self.refresh_watch()

    def _watch_save(self):
        path = self.we_path.get().strip()
        if not path or not os.path.isdir(path):
            messagebox.showwarning("提示", "请选择有效需归类文件夹"); return
        try:
            interval = int(self.we_interval.get() or 5)
        except Exception:
            interval = 5
        task = {"path": path,
                "project": self._pid_by_name(self.we_project.get()),
                "mode": _key_of(WATCH_MODE_LABEL, self.we_mode.get(), "realtime"),
                "interval": interval}
        tasks = config.get("watch_tasks", [])
        idx = self.watch_edit_idx
        if idx is None:
            tasks.append(task)
        elif 0 <= idx < len(tasks):
            tasks[idx] = task
        config.set_value("watch_tasks", tasks)
        self._close_inline(self.watch_tree)
        self.watch_edit_idx = None
        self.watch_editor = None
        self.app.restart_watcher()
        self.refresh_watch()
        self._refresh_scrollregion()

    def _watch_delete(self, idx):
        tasks = config.get("watch_tasks", [])
        if 0 <= idx < len(tasks):
            tasks.pop(idx)
            config.set_value("watch_tasks", tasks)
            if self.watch_edit_idx == idx:
                self._close_inline(self.watch_tree)
                self.watch_edit_idx = None
                self.watch_editor = None
            self.app.restart_watcher()
            self.refresh_watch()
            self._refresh_scrollregion()

    def refresh_watch(self):
        for i in self.watch_tree.get_children():
            self.watch_tree.delete(i)
        for i, t in enumerate(config.get("watch_tasks", [])):
            proj = "全局" if not t.get("project") else config.project_name(t.get("project"))
            self.watch_tree.insert("", "end", iid=str(i), values=(
                t["path"], proj,
                _label_of(WATCH_MODE_LABEL, t.get("mode", "realtime")),
                t.get("interval", 5), "修改", "删除"))
        self._insert_add_row(self.watch_tree, "＋ 新增需归类文件夹")

    # ==================== 通用操作 ====================
    def refresh_all(self):
        opts = self._project_options()
        main_key = config.get("main_skin", "cat")
        self.main_skin_var.set(ui_theme.SKINS.get(main_key, ui_theme.SKINS["cat"])["label"])
        self.win_combo["values"] = opts
        if opts and self.win_project.get() not in opts:
            self.win_project.set(opts[0])
        for i in self.proj_tree.get_children():
            self.proj_tree.delete(i)
        for p in config.projects():
            self.proj_tree.insert("", "end", iid=p["id"], values=(p["name"], p["root"], "修改", "删除"))
        self._insert_add_row(self.proj_tree, "＋ 新增项目")
        self.load_window_settings()
        self.refresh_watch()
        self.refresh_whitelist()
        self.load_rules()
        if getattr(self, "we_project", None) and opts and self.we_project.get() not in opts:
            self.we_project.set(opts[0])
        if getattr(self, "wl_scope", None) and opts and self.wl_scope.get() not in opts:
            self.wl_scope.set(opts[0])

    def apply_main_skin(self):
        label = self.main_skin_var.get()
        key = next((k for k, v in ui_theme.SKINS.items() if v["label"] == label), "cat")
        self.app.apply_main_skin(key)
        messagebox.showinfo("已应用", f"大窗口主题已切换为「{label}」，悬浮窗主题不受影响。")

    def selected_project_id(self):
        name = self.win_project.get()
        if name == "全局":
            return None
        for p in config.projects():
            if p["name"] == name:
                return p["id"]
        return config.projects()[0]["id"] if config.projects() else "work"

    def load_window_settings(self):
        pid = self.selected_project_id()
        skin_key = config.skin_of(pid) if pid else config.get("main_skin", "cat")
        self.skin_var.set(ui_theme.SKINS.get(skin_key, ui_theme.SKINS["cat"])["label"])
        self.v_show.set(config.is_visible(pid) if pid else True)
        self.v_fixed.set(config.is_fixed(pid) if pid else True)

    def apply_window_settings(self):
        pid = self.selected_project_id()
        cfg = config.load()
        skin_label = self.skin_var.get()
        skin_key = next((k for k, v in ui_theme.SKINS.items() if v["label"] == skin_label), "cat")
        targets = [p["id"] for p in config.projects()] if pid is None else [pid]
        for t in targets:
            cfg["show_projects"][t] = self.v_show.get()
            cfg["fixed_projects"][t] = self.v_fixed.get()
            cfg["skin_" + t] = skin_key
        cfg["always_on_top"] = self.v_top.get()
        config.save()
        self.app.refresh_badges()
        for w in self.app.drop_windows:
            w.apply_skin(config.skin_of(w.pid))
            w.win.attributes("-topmost", self.v_top.get())
            w._apply_fixed()
        for b in self.app.badges:
            b.apply_skin(config.skin_of(b.pid))
        messagebox.showinfo("已保存", "窗口设置已生效。")

    # ==================== 分类规则（表格行内增删改） ====================
    def _logic(self):
        rules_box = self._section("rules", "分类规则")
        bar = ttk.Frame(rules_box); bar.pack(fill="x", padx=8, pady=6)
        ttk.Label(bar, text="归档项目：").pack(side="left")
        self.logic_project = tk.StringVar()
        self.logic_project_combo = ttk.Combobox(bar, textvariable=self.logic_project, state="readonly", width=18)
        self.logic_project_combo.pack(side="left")
        self.logic_project_combo.bind("<<ComboboxSelected>>", lambda e: self.load_rules())

        wrap = ttk.Frame(rules_box); wrap.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.rule_tree = ttk.Treeview(wrap, columns=("type", "pattern", "prio", "cat", "edit", "del"),
                                      show="headings", height=11)
        self._setup_columns(self.rule_tree, (
            ("type", "匹配方式", 90, 68, False), ("pattern", "表达式", 320, 130, False),
            ("prio", "优先级", 80, 62, False), ("cat", "归入文件夹", 400, 140, False),
            ("edit", "修改", 54, 48, True), ("del", "删除", 54, 48, True)))
        self.rule_tree.pack(fill="both", expand=True, padx=(0, 10))
        self._bind_table_actions(self.rule_tree, "#5", "#6",
                                 lambda: self._rule_open_editor(None),
                                 lambda iid: self._rule_open_editor(int(iid)),
                                 lambda iid: self._rule_delete(int(iid)))

        self.re_cat = tk.StringVar()
        self.re_type = tk.StringVar()
        self.re_pat = tk.StringVar()
        self.re_prio = tk.StringVar()
        self.rule_edit_id = None
        self.rule_editor = None

    def _pid_of_logic(self):
        if self.logic_project.get() == "全局":
            return ""
        for p in config.projects():
            if p["name"] == self.logic_project.get():
                return p["id"]
        return config.projects()[0]["id"] if config.projects() else "work"

    def _logic_rows(self):
        """「全局」视图展示全部项目规则；具体项目只展示该项目自己的规则。"""
        pid = self._pid_of_logic()
        return db.list_rules(None) if pid == "" else db.list_rules(pid)

    def _folder_display(self, domain, category):
        """归入文件夹列只显示指定归档目录下的文件夹名字，不显示 C/D 盘完整路径。"""
        return category

    def _category_path(self, domain, category):
        """行内编辑用的目录路径：只取当前项目归档根目录下的文件夹，避免旧 C 盘档案混入。"""
        root = config.domain_root(domain) if domain else ""
        if root:
            root_abs = os.path.normcase(os.path.abspath(root))
            for f in db.list_folders(domain):
                if f["name"] == category and f["path"] and os.path.isdir(f["path"]):
                    p = os.path.normcase(os.path.abspath(f["path"]))
                    if p == root_abs or p.startswith(root_abs + os.sep):
                        return f["path"]
            return os.path.join(root, category)
        for f in db.list_folders(domain) + db.list_folders(""):
            if f["name"] == category and f["path"] and os.path.isdir(f["path"]):
                return f["path"]
        return category

    def load_rules(self):
        opts = self._project_options()
        self.logic_project_combo["values"] = opts
        if opts and self.logic_project.get() not in opts:
            self.logic_project.set(opts[0])
        for i in self.rule_tree.get_children():
            self.rule_tree.delete(i)
        for r in self._logic_rows():
            folder = self._folder_display(r["domain"], r["category"])
            self.rule_tree.insert("", "end", iid=str(r["id"]), values=(
                _label_of(MATCH_TYPE_LABEL, r["match_type"]),
                r["pattern"][:120], r["priority"], folder, "修改", "删除"))
        self._insert_add_row(self.rule_tree, "＋ 新增规则")

    def _rule_open_editor(self, rid=None):
        row = None
        if rid is not None:
            row = next((r for r in self._logic_rows()
                        if str(r["id"]) == str(rid)), None)
            if not row:
                return
        self.rule_edit_id = row["id"] if row else None
        self.re_cat.set(self._category_path(row["domain"], row["category"]) if row
                        else (config.domain_root(self._pid_of_logic()) or ""))
        self.re_type.set(_label_of(MATCH_TYPE_LABEL, row["match_type"]) if row else "")
        self.re_pat.set(row["pattern"] if row else "")
        self.re_prio.set(str(row["priority"]) if row else "")
        iid = str(rid) if row else self._insert_new_row(self.rule_tree)
        specs = [("combo", self.re_type, list(MATCH_TYPE_LABEL.values()), True),
                 ("entry", self.re_pat), ("digit", self.re_prio),
                 ("path", self.re_cat, "dir"), ("save",), ("cancel",)]
        self.rule_editor = self._start_inline(
            self.rule_tree, iid, specs, self._rule_save,
            lambda: self._rule_cancel(rid))

    def _rule_cancel(self, rid=None):
        self._close_inline(self.rule_tree)
        self.rule_edit_id = None
        self.rule_editor = None
        if rid is not None:
            self.load_rules()

    def _rule_save(self):
        folder, pat = self.re_cat.get().strip(), self.re_pat.get().strip()
        if not folder or not pat:
            messagebox.showwarning("提示", "请选择归入文件夹并填写表达式"); return
        domain = self._pid_of_logic()
        root = config.domain_root(domain) if domain else ""
        if root and not os.path.isabs(folder):
            folder = os.path.join(root, folder)
        cat = os.path.basename(os.path.normpath(folder))
        if not cat:
            messagebox.showwarning("提示", "请选择有效的归入文件夹"); return
        try:
            prio = int(self.re_prio.get() or 20)
        except Exception:
            prio = 20
        type_key = _key_of(MATCH_TYPE_LABEL, self.re_type.get(), "keyword")
        db.upsert_folder(domain, cat, os.path.abspath(folder), "规则指定归入文件夹")
        if self.rule_edit_id is None:
            db.add_rule(domain, cat, type_key, pat, prio, source="user")
        else:
            db.update_rule(self.rule_edit_id, category=cat, match_type=type_key,
                           pattern=pat, priority=prio)
        self._close_inline(self.rule_tree)
        self.rule_edit_id = None
        self.rule_editor = None
        self.load_rules()
        self._refresh_scrollregion()

    def _rule_delete(self, rid):
        db.delete_rule(int(rid))
        if self.rule_edit_id == int(rid):
            self._close_inline(self.rule_tree)
            self.rule_edit_id = None
            self.rule_editor = None
        self.load_rules()
        self._refresh_scrollregion()

    # ==================== 白名单（表格行内增删改） ====================
    def _whitelist(self):
        wl = self._section("whitelist", "白名单")
        wt = ttk.Frame(wl); wt.pack(fill="x", padx=8, pady=(0, 6))
        self.wl_tree = ttk.Treeview(wt, columns=("kind", "value", "scope", "note", "edit", "del"),
                                    show="headings", height=5)
        self._setup_columns(self.wl_tree, (
            ("kind", "类型", 80, 66, False), ("value", "值", 360, 140, False),
            ("scope", "范围", 100, 68, False), ("note", "说明", 140, 80, False),
            ("edit", "修改", 54, 48, True), ("del", "删除", 54, 48, True)))
        self.wl_tree.pack(fill="both", expand=True, padx=(0, 10))
        self._bind_table_actions(self.wl_tree, "#5", "#6",
                                 lambda: self._wl_open_editor(None),
                                 lambda iid: self._wl_open_editor(int(iid)),
                                 lambda iid: self._wl_delete(int(iid)))

        self.wl_kind = tk.StringVar()
        self.wl_value = tk.StringVar()
        self.wl_scope = tk.StringVar(value="全局")
        self.wl_note = tk.StringVar()
        self.wl_edit_id = None
        self.wl_editor = None

    def _wl_open_editor(self, wid=None):
        row = None
        if wid is not None:
            row = next((r for r in db.list_whitelist(None) if str(r["id"]) == str(wid)), None)
            if not row:
                return
        self.wl_edit_id = row["id"] if row else None
        opts = self._project_options()
        self.wl_kind.set(_label_of(WL_KIND_LABEL, row["kind"]) if row else "")
        self.wl_value.set(row["value"] if row else "")
        self.wl_scope.set("全局" if not row or not row["domain"]
                          else config.project_name(row["domain"]))
        self.wl_note.set(row["note"] if row else "")
        iid = str(wid) if row else self._insert_new_row(self.wl_tree)
        specs = [("combo", self.wl_kind, list(WL_KIND_LABEL.values()), True),
                 ("auto", self.wl_value, self.wl_kind),
                 ("combo", self.wl_scope, opts, True),
                 ("entry", self.wl_note), ("save",), ("cancel",)]
        self.wl_editor = self._start_inline(
            self.wl_tree, iid, specs, self._wl_save,
            lambda: self._wl_cancel(wid))

    def _wl_cancel(self, wid=None):
        self._close_inline(self.wl_tree)
        self.wl_edit_id = None
        self.wl_editor = None
        if wid is not None:
            self.refresh_whitelist()

    def _wl_save(self):
        kind = _key_of(WL_KIND_LABEL, self.wl_kind.get(), "folder")
        value = self.wl_value.get().strip()
        if not value:
            messagebox.showwarning("提示", "请填写或浏览选择白名单值"); return
        if kind == "file" and not os.path.isfile(value):
            messagebox.showwarning("提示", "文件不存在：" + value); return
        if kind == "folder" and not os.path.isdir(value):
            messagebox.showwarning("提示", "文件夹不存在：" + value); return
        domain = "" if self.wl_scope.get() == "全局" else self._pid_by_name(self.wl_scope.get())
        note = self.wl_note.get().strip()
        if self.wl_edit_id is None:
            db.add_whitelist(kind, value, domain=domain, note=note)
        else:
            db.update_whitelist(self.wl_edit_id, kind=kind, value=value, domain=domain, note=note)
        self._close_inline(self.wl_tree)
        self.wl_edit_id = None
        self.wl_editor = None
        self.refresh_whitelist()
        self._refresh_scrollregion()

    def _wl_delete(self, wid):
        db.remove_whitelist(int(wid))
        if self.wl_edit_id == int(wid):
            self._close_inline(self.wl_tree)
            self.wl_edit_id = None
            self.wl_editor = None
        self.refresh_whitelist()
        self._refresh_scrollregion()

    def refresh_whitelist(self):
        if not getattr(self, "wl_tree", None):
            return
        for i in self.wl_tree.get_children():
            self.wl_tree.delete(i)
        for r in db.list_whitelist(None):
            scope = "全局" if not r["domain"] else config.project_name(r["domain"])
            self.wl_tree.insert("", "end", iid=str(r["id"]),
                                values=(_label_of(WL_KIND_LABEL, r["kind"]),
                                        r["value"], scope, r["note"], "修改", "删除"))
        self._insert_add_row(self.wl_tree, "＋ 新增")

    # ==================== 关于 / 交流群反馈 ====================
    QQ_GROUP = "1105823750"

    def _about(self):
        """关于卡片：版本号、作者、GitHub 地址与 QQ 交流群（参考 LocalSend 行布局）。"""
        box = self._section("about", "关于")
        s = ui_theme.skin(config.get("main_skin", "cat"))
        card_bg = s.get("card", s["bg"])
        frame = tk.Frame(box, bg=card_bg)
        frame.pack(fill="x", padx=10, pady=6)
        self._about_widgets = [(frame, "bg")]
        self._about_pills = []

        def _label(parent, text, color_key, font, **kw):
            w = tk.Label(parent, text=text, bg=card_bg, fg=s[color_key],
                         font=font, **kw)
            self._about_widgets.append((w, color_key))
            return w

        def _row():
            r = tk.Frame(frame, bg=card_bg)
            r.pack(fill="x", pady=5)
            self._about_widgets.append((r, "bg"))
            return r

        def _pill(parent, text, cmd, width=78):
            b = ui_theme.pill_button(parent, text, cmd, s, width=width)
            b.pack(side="right", padx=(6, 0))
            self._about_pills.append(b)
            return b

        _label(frame, f"桌面文件归档助手  v{config.VERSION}", "fg",
               ("Microsoft YaHei UI", 13, "bold"), anchor="w").pack(anchor="w", pady=(0, 6))

        r = _row()
        _label(r, "作者", "fg", ("Microsoft YaHei UI", 11)).pack(side="left")
        _label(r, config.AUTHOR, "accent",
               ("Microsoft YaHei UI", 11, "bold")).pack(side="left", padx=8)

        r = _row()
        _label(r, "GitHub", "fg", ("Microsoft YaHei UI", 11)).pack(side="left")
        gh_url = config.get("github_url") or config.GITHUB_URL
        gh = _label(r, gh_url, "accent", ("Microsoft YaHei UI", 10), cursor="hand2")
        gh.pack(side="left", padx=8)
        gh.bind("<Button-1>", lambda _e: self._open_github())
        _pill(r, "复制", self._copy_github, 72)
        _pill(r, "打开", self._open_github, 72)

        r = _row()
        _label(r, "QQ 交流群", "fg", ("Microsoft YaHei UI", 11)).pack(side="left")
        qq = _label(r, self.QQ_GROUP, "accent",
                    ("Microsoft YaHei UI", 12, "bold"), cursor="hand2")
        qq.pack(side="left", padx=8)
        qq.bind("<Button-1>", lambda _e: self._copy_qq_group())
        self._qq_copy_btn = _pill(r, "复制群号", self._copy_qq_group, 84)

        _label(frame,
               "遇到 Bug、有功能建议或想交流用法，欢迎通过 GitHub 与 QQ 群反馈。\n"
               "程序纯本地运行，文件与规则仅保存在本机，不会上传。",
               "muted", ("Microsoft YaHei UI", 10), justify="left", anchor="w").pack(anchor="w", pady=(6, 0))
        self._refresh_scrollregion()

    def _github_url(self):
        return config.get("github_url") or config.GITHUB_URL

    def _open_github(self):
        try:
            webbrowser.open(self._github_url())
        except Exception:
            pass

    def _copy_github(self):
        try:
            root = self.winfo_toplevel()
            url = self._github_url()
            root.clipboard_clear()
            root.clipboard_append(url)
            root.update_idletasks()
            btn = getattr(self, "_about_pills", [None])[0]
            if btn is not None:
                btn._text = "已复制"
                btn._draw()
                self.after(1800, lambda: (setattr(btn, "_text", "复制"), btn._draw()))
        except Exception:
            pass

    def _copy_qq_group(self):
        try:
            root = self.winfo_toplevel()
            root.clipboard_clear()
            root.clipboard_append(self.QQ_GROUP)
            root.update_idletasks()
            btn = getattr(self, "_qq_copy_btn", None)
            if btn is not None and hasattr(btn, "_draw"):
                btn._text = "已复制"
                btn._draw()
                self.after(1800, lambda: (setattr(btn, "_text", "复制群号"), btn._draw()))
        except Exception:
            pass
