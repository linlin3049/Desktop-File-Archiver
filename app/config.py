"""配置管理：%APPDATA%/FileNest/config.json（归档项目模型）"""
import json
import os
import sys
import threading
import time

APP_NAME = "FileNest"
VERSION = "1.0.0"
AUTHOR = "林霖"
GITHUB_URL = "https://github.com/linlin3049/Desktop-File-Archiver"
APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~")
DATA_DIR = os.path.join(APPDATA, APP_NAME)
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DB_PATH = os.path.join(DATA_DIR, "filenest.db")
LOG_DIR = os.path.join(DATA_DIR, "logs")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

_HOME = os.path.expanduser("~")
_BASE = os.path.join(_HOME, "Documents", APP_NAME)

DEFAULTS = {
    "projects": [
        {"id": "work", "name": "归档项目1", "root": os.path.join(_BASE, "归档项目1")},
        {"id": "personal", "name": "归档项目2", "root": os.path.join(_BASE, "归档项目2")},
    ],
    "show_projects": {"work": True, "personal": True},
    "fixed_projects": {"work": True, "personal": True},
    "skin_work": "cat",
    "skin_personal": "lace",
    "main_skin": "cat",               # 主界面（大窗口）主题，与小窗口各自独立
    "always_on_top": True,
    "preview_before_archive": True,
    "float_enabled": True,           # 悬浮窗总开关：每个可见项目一个悬浮球，点击展开/收起小窗口
    "float_drop_action": "auto",     # 拖到悬浮球：auto=直接归档不预览 | preview=打开小窗口并预览
    "float_pos": {},                 # {pid: [x,y]} 悬浮球位置
    "watch_tasks": [],               # {"path":..., "project":id, "mode":"realtime|timer", "interval":5}
    "autostart": False,
    "window_pos": {},                # {id: [x,y,w,h]}
    "first_run": True,
    "config_version": 2,
    # 自动生成规则长期遵守的规定：纯关键词与纯后缀分开，绝不混在同一条规则里
    "rule_policy": {"split_keyword_and_suffix": True, "unique_suffix_only": True},
    "github_url": GITHUB_URL,
}

_LOCK = threading.RLock()
_CACHE = None


def asset_path(rel):
    """开发态与 onefile 打包态的资源路径"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, rel)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel)


def load():
    global _CACHE
    with _LOCK:
        if _CACHE is not None:
            return _CACHE
        cfg = json.loads(json.dumps(DEFAULTS))
        try:
            if os.path.exists(CONFIG_PATH):
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    user = json.load(f)
                legacy_root = {"work": user.get("work_root"), "personal": user.get("personal_root")}
                for k, v in user.items():
                    if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                        cfg[k].update(v)
                    else:
                        cfg[k] = v
                # 旧版配置迁移
                legacy_skin = {"ocean": "tech", "sunset": "cat", "forest": "forest",
                               "ink": "space", "sakura": "lace", "paper": "lace"}
                if "projects" not in user:
                    for p in cfg["projects"]:
                        if legacy_root.get(p["id"]):
                            p["root"] = legacy_root[p["id"]]
                        cfg["show_projects"][p["id"]] = True
                        if "skin_" + p["id"] in user:
                            cfg["skin_" + p["id"]] = legacy_skin.get(
                                user["skin_" + p["id"]], "cat")
                for p in cfg["projects"]:
                    key = "skin_" + p["id"]
                    if cfg.get(key) not in ("cat", "lace", "tech", "forest", "space"):
                        cfg[key] = legacy_skin.get(cfg.get(key), "cat")
                if int(user.get("config_version", 1)) < 2:
                    cfg["show_projects"] = {p["id"]: True for p in cfg["projects"]}
                    cfg["config_version"] = 2
        except Exception:
            pass
        cfg.pop("split_enabled", None)  # 已取消的第二分类设置，清理旧配置残留
        _CACHE = cfg
        return cfg


def save():
    with _LOCK:
        cfg = load()
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass


def set_value(key, value, save_now=True):
    cfg = load()
    cfg[key] = value
    if save_now:
        save()
    return cfg


def get(key, default=None):
    return load().get(key, default)


def rule_policy():
    """返回持久化的自动规则生成规定，旧配置缺键时自动补齐并落盘。"""
    cfg = load()
    policy = cfg.get("rule_policy")
    if not isinstance(policy, dict):
        policy = {}
    defaults = DEFAULTS["rule_policy"]
    changed = policy != cfg.get("rule_policy")
    for k, v in defaults.items():
        policy.setdefault(k, v)
    cfg["rule_policy"] = policy
    if changed:
        save()
    return dict(policy)


def projects():
    cfg = load()
    return cfg.setdefault("projects", json.loads(json.dumps(DEFAULTS["projects"])))


def project(pid):
    for p in projects():
        if p["id"] == pid:
            return p
    return None


def project_name(pid):
    p = project(pid)
    return p["name"] if p else "归档项目"


def domain_root(pid):
    p = project(pid)
    if p:
        return p["root"]
    return load().get("work_root") if pid == "work" else load().get("personal_root")


def add_project(name, root=None):
    cfg = load()
    pid = "p" + str(int(time.time() * 1000))
    root = os.path.abspath(root) if root else os.path.join(
        _BASE, name.strip().replace("\\", "").replace("/", "")[:30])
    cfg["projects"].append({"id": pid, "name": name.strip()[:30], "root": root})
    cfg["show_projects"][pid] = True
    cfg["fixed_projects"][pid] = True
    cfg["skin_" + pid] = "cat"
    os.makedirs(root, exist_ok=True)
    save()
    return pid


def rename_project(pid, name):
    p = project(pid)
    if p and name.strip():
        p["name"] = name.strip()[:30]
        save()
        return True
    return False


def set_project_root(pid, root):
    """仅修改项目归档根目录（接管已归类目录请用 classifier.adopt_project_root）。"""
    p = project(pid)
    if p and root:
        p["root"] = os.path.abspath(root)
        save()
        return True
    return False


def remove_project(pid):
    cfg = load()
    if len(cfg["projects"]) <= 1:
        return False
    cfg["projects"] = [p for p in cfg["projects"] if p["id"] != pid]
    cfg["show_projects"].pop(pid, None)
    cfg["fixed_projects"].pop(pid, None)
    cfg["window_pos"].pop(pid, None)
    save()
    return True


def is_fixed(pid):
    return bool(load().get("fixed_projects", {}).get(pid, True))


def is_visible(pid):
    return bool(load().get("show_projects", {}).get(pid, True))


def skin_of(pid):
    return load().get("skin_" + pid) or "cat"


def ensure_roots():
    for p in projects():
        try:
            os.makedirs(p["root"], exist_ok=True)
        except Exception:
            pass
