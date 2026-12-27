"""归类预览：手动调整目标文件夹、批量归档"""
import os
import tkinter as tk
from tkinter import ttk, messagebox

from . import classifier, config, db


class PreviewTab(ttk.Frame):
    COLS = ("sel", "name", "domain", "category", "conf", "reason")

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.decisions = {}
        self._build()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", padx=10, pady=(10, 6))
        ttk.Label(top, text="归类预览（点击“选”列可勾选/取消）", font=("Microsoft YaHei UI", 11, "bold")).pack(side="left")
        ttk.Button(top, text="刷新建议", command=self.refresh_suggestions).pack(side="right")
        ttk.Button(top, text="清空预览", command=self.clear_all).pack(side="right", padx=6)

        folder_box = ttk.LabelFrame(self, text="现有文件夹预览", width=210)
        folder_box.pack(side="right", fill="y", padx=(0, 10), pady=(10, 6))
        self.folder_tree = ttk.Treeview(folder_box, columns=("count",), show="tree headings", height=14)
        self.folder_tree.heading("#0", text="文件夹")
        self.folder_tree.heading("count", text="数量")
        self.folder_tree.column("#0", width=140)
        self.folder_tree.column("count", width=42, anchor="center")
        self.folder_tree.pack(fill="y", expand=True, padx=6, pady=6)

        wrap = ttk.Frame(self)
        wrap.pack(side="left", fill="both", expand=True, padx=10)
        self.tree = ttk.Treeview(wrap, columns=self.COLS, show="headings", selectmode="extended")
        heads = {"sel": ("选", 34), "name": ("文件名", 260), "domain": ("归属", 70),
                 "category": ("建议文件夹", 150), "conf": ("置信度", 70), "reason": ("判定依据", 320)}
        for c in self.COLS:
            self.tree.heading(c, text=heads[c][0])
            self.tree.column(c, width=heads[c][1], anchor="center" if c in ("sel", "domain", "conf") else "w")
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self._on_click)

        edit = ttk.LabelFrame(self, text="手动调整选中文件的归类")
        edit.pack(fill="x", padx=10, pady=8)
        ttk.Label(edit, text="目标文件夹：").pack(side="left", padx=(8, 4), pady=8)
        self.cat_var = tk.StringVar()
        self.cat_combo = ttk.Combobox(edit, textvariable=self.cat_var, width=26)
        self.cat_combo.pack(side="left", pady=8)
        ttk.Button(edit, text="应用到选中项", command=self.apply_category).pack(side="left", padx=6)
        ttk.Label(edit, text="调整说明（可选）：").pack(side="left", padx=(12, 4))
        self.note_var = tk.StringVar()
        ttk.Entry(edit, textvariable=self.note_var, width=22).pack(side="left", padx=2)
        ttk.Button(edit, text="记录修正", command=self.save_correction_only).pack(side="left", padx=6)

        act = ttk.Frame(self)
        act.pack(fill="x", padx=10, pady=(0, 10))
        self.status = ttk.Label(act, text="暂无待归档文件。可从桌面窗口拖入，或点“选择文件”。")
        self.status.pack(side="left")
        ttk.Button(act, text="移除选中", command=self.remove_selected).pack(side="right", padx=4)
        ttk.Button(act, text="归档选中", command=lambda: self.archive(True)).pack(side="right", padx=4)
        ttk.Button(act, text="归档全部", command=lambda: self.archive(False)).pack(side="right", padx=4)

    # ---------- 数据 ----------
    def set_decisions(self, decisions):
        for d in decisions:
            self.decisions[d["src"]] = d
        self._render()
        self.refresh_folder_list()

    def _render(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for src, d in self.decisions.items():
            self.tree.insert("", "end", iid=src, values=(
                "☑" if d.get("selected", True) else "☐",
                d.get("name", ""), "工作" if d.get("domain") == "work" else "个人",
                d.get("category", ""), f"{float(d.get('confidence', 0)):.0%}",
                d.get("reason", "")[:80]))
        n = len(self.decisions)
        self.status.configure(text=f"待归档 {n} 项" if n else "暂无待归档文件")

    def refresh_folder_list(self):
        names = set()
        for i in self.folder_tree.get_children():
            self.folder_tree.delete(i)
        for domain, label in (("work", "工作文件"), ("personal", "个人文件")):
            root_node = self.folder_tree.insert("", "end", text=label, values=("",))
            root = config.domain_root(domain)
            sub_names = []
            if root and os.path.isdir(root):
                for entry in sorted(os.scandir(root), key=lambda e: e.name):
                    if entry.is_dir() and not entry.name.startswith("."):
                        sub_names.append(entry.name)
                        try:
                            n = sum(1 for f in os.scandir(entry.path) if f.is_file())
                        except Exception:
                            n = 0
                        self.folder_tree.insert(root_node, "end", text=entry.name, values=(n,))
            names.update(sub_names)
            self.folder_tree.item(root_node, values=(len(sub_names),))
            self.folder_tree.item(root_node, open=True)
        names.update(f["name"] for f in db.list_folders())
        names.update(["待分类"])
        self.cat_combo["values"] = sorted(names)

    def refresh_suggestions(self):
        if not self.decisions:
            return
        groups = {}
        for d in self.decisions.values():
            groups.setdefault(d["domain"], []).append(d)
        updated = []
        for domain, ds in groups.items():
            paths = [d["src"] for d in ds]
            for r in classifier.analyze_paths(paths, domain):
                old = self.decisions.get(r["src"], {})
                r["selected"] = old.get("selected", True)
                updated.append(r)
        for r in updated:
            if r["src"] in self.decisions and r.get("id"):
                db.delete_file(r["id"])
            self.decisions[r["src"]] = r
        self._render()
        messagebox.showinfo("完成", "已根据当前规则重新分析。")

    def _on_click(self, event):
        region = self.tree.identify_region(event.x, event.y)
        if region != "cell":
            return
        col = self.tree.identify_column(event.x)
        iid = self.tree.identify_row(event.y)
        if col == "#1" and iid in self.decisions:
            d = self.decisions[iid]
            d["selected"] = not d.get("selected", True)
            vals = list(self.tree.item(iid, "values"))
            vals[0] = "☑" if d["selected"] else "☐"
            self.tree.item(iid, values=vals)

    def selected_items(self):
        out = []
        for src, d in self.decisions.items():
            if d.get("selected", True):
                out.append(d)
        selected_rows = set(self.tree.selection())
        if selected_rows:
            out = [d for d in out if d["src"] in selected_rows] or out
        return out

    def apply_category(self):
        cat = self.cat_var.get().strip()
        if not cat:
            messagebox.showwarning("提示", "请先填写或选择目标文件夹")
            return
        rows = self.tree.selection()
        if not rows:
            messagebox.showinfo("提示", "请先在列表中选中文件（可按住 Ctrl 多选）")
            return
        for iid in rows:
            if iid in self.decisions:
                self.decisions[iid]["category"] = cat
                if self.decisions[iid].get("id"):
                    db.update_file(self.decisions[iid]["id"], category=cat)
        self._render()
        for iid in rows:
            self.tree.selection_add(iid)

    def save_correction_only(self):
        rows = self.tree.selection()
        if not rows:
            messagebox.showinfo("提示", "请先选中文件")
            return
        note = self.note_var.get().strip()
        n = 0
        for iid in rows:
            d = self.decisions.get(iid)
            if d and d.get("id") and classifier.correct_decision(d["id"], d["category"], note):
                n += 1
        self.note_var.set("")
        messagebox.showinfo("已记录", f"已沉淀 {n} 条人工修正到规则记忆。")

    def remove_selected(self):
        for iid in list(self.tree.selection()):
            d = self.decisions.pop(iid, None)
            if d and d.get("id"):
                db.delete_file(d["id"])
        self._render()

    def clear_all(self):
        for d in self.decisions.values():
            if d.get("id"):
                db.delete_file(d["id"])
        self.decisions.clear()
        self._render()

    def archive(self, only_selected):
        items = self.selected_items() if only_selected else list(self.decisions.values())
        if not items:
            messagebox.showinfo("提示", "没有可归档的文件")
            return
        move = not messagebox.askyesno("归档方式", "是否复制文件到目标文件夹？\n选“否”则移动原文件（推荐）。")
        done_all, failed_all = [], []
        groups = {}
        for d in items:
            groups.setdefault(d.get("domain", "work"), []).append(d)
        for domain, group in groups.items():
            done, failed, _batch = classifier.archive_decisions(group, domain, move=move)
            done_all.extend(done)
            failed_all.extend(failed)
        done_src = {r["src"] for r in done_all}
        for src in list(self.decisions):
            if src in done_src:
                self.decisions.pop(src, None)
        for w in self.app.drop_windows:
            w.consume()
        self._render()
        msg = f"成功归档 {len(done_all)} 项"
        if failed_all:
            msg += f"，失败 {len(failed_all)} 项：\n" + "\n".join(f"{n}：{e}" for n, e in failed_all[:5])
        messagebox.showinfo("归档完成", msg)
        if self.app.on_archived:
            self.app.on_archived()
