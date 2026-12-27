"""后台归档：可监听桌面/任意文件夹，支持实时监听与定时扫描两种模式。"""
import os
import threading
import time

from . import classifier, config, db


class FolderWatcher:
    def __init__(self, log=None):
        self.log = log or (lambda *a: None)
        self.stop_flag = threading.Event()
        self.thread = None
        self.seen = {}       # 实时模式：path -> (mtime, stable_count)
        self.last_paths = set()
        self.last_timer = {} # 定时模式：task_key -> 上次执行时间

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_flag.clear()
        self.last_paths = set(self._collect_all())
        self.thread = threading.Thread(target=self._loop, daemon=True, name="FileNestWatcher")
        self.thread.start()
        self.log("后台归档已启动")

    def stop(self):
        self.stop_flag.set()
        self.thread = None

    def _tasks(self):
        return [t for t in config.get("watch_tasks", [])
                if t.get("path") and os.path.isdir(t["path"])]

    def _collect_all(self):
        out = set()
        for t in self._tasks():
            try:
                for e in os.scandir(t["path"]):
                    if e.is_file() and not e.name.startswith("~$"):
                        out.add(os.path.abspath(e.path))
            except Exception:
                pass
        return out

    def _loop(self):
        while not self.stop_flag.is_set():
            try:
                self._tick()
            except Exception as e:
                self.log("后台归档异常：" + str(e))
            self.stop_flag.wait(3)

    def _tick(self):
        tasks = self._tasks()
        current = self._collect_all()
        # ---- 实时模式 ----
        for path in current - self.last_paths:
            try:
                self.seen[path] = (os.path.getmtime(path), 0)
            except Exception:
                pass
        for path in list(self.seen):
            if path not in current:
                self.seen.pop(path, None)
        self.last_paths = current

        for path, (mt, count) in list(self.seen.items()):
            try:
                now_mt = os.path.getmtime(path)
            except Exception:
                self.seen.pop(path, None); continue
            if abs(now_mt - mt) < 0.01:
                self.seen[path] = (now_mt, count + 1)
            else:
                self.seen[path] = (now_mt, 0)
                continue
            if count < 1:
                continue
            self.seen.pop(path, None)
            task = self._task_for(path, tasks, "realtime")
            if not task or not os.path.isfile(path):
                continue
            self.log("监听到新文件：" + os.path.basename(path))
            self._archive(path, task)

        # ---- 定时模式 ----
        now = time.time()
        for i, t in enumerate(tasks):
            if t.get("mode") != "timer":
                continue
            interval = max(1, int(t.get("interval", 5))) * 60
            key = f"{i}:{t['path']}"
            if now - self.last_timer.get(key, 0) < interval and self.last_timer.get(key):
                continue
            self.last_timer[key] = now
            try:
                files = [os.path.abspath(e.path) for e in os.scandir(t["path"])
                         if e.is_file() and not e.name.startswith("~$")]
            except Exception:
                continue
            if files:
                self.log(f"定时扫描 {t['path']}，发现 {len(files)} 个文件")
            for path in files:
                self._archive(path, t)

    def _task_for(self, path, tasks, mode):
        for t in tasks:
            if t.get("mode") != mode:
                continue
            try:
                if os.path.commonpath([path, os.path.abspath(t["path"])]) == os.path.abspath(t["path"]):
                    return t
            except Exception:
                continue
        return None

    def _archive(self, path, task):
        if not os.path.isfile(path):
            return
        # project 为空表示「全局」：在所有可用项目中按规则命中度选一个最优项目
        chosen = (task.get("project") or "").strip()
        candidates = [chosen] if chosen else [p["id"] for p in config.projects()]
        allowed = [pid for pid in candidates if not db.is_whitelisted(path, pid)]
        if not allowed:
            self.log("白名单跳过（不识别）：" + os.path.basename(path))
            return
        pid = allowed[0]
        if len(allowed) > 1:
            best = None
            for cand in allowed:
                try:
                    ds = classifier.analyze_paths([path], cand, commit=False)
                    if not ds:
                        continue
                    miss = ds[0].get("category") == "待分类"
                    score = (0 if miss else 1, float(ds[0].get("confidence", 0)))
                    if best is None or score > best[0]:
                        best = (score, cand)
                except Exception:
                    continue
            if best:
                pid = best[1]
        try:
            done, failed, _batch = classifier.archive_paths([path], pid)
            if done:
                self.log("已自动归档：" + os.path.basename(path))
            elif failed:
                self.log("自动归档失败：" + str(failed[0]))
        except Exception as e:
            self.log("自动归档失败：" + str(e))
