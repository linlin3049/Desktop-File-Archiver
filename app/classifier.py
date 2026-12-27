"""统一分类调度：本地规则判定；含预览、归档、人工修正、记忆沉淀。"""
import os
import shutil
import time

from . import config, db, extract, rules


def existing_folders(domain):
    """文件夹来源：数据库档案 + 当前根目录实际存在的一级子目录。"""
    names = []
    for f in db.list_folders(domain):
        if f["name"] not in names:
            names.append(f["name"])
    root = config.domain_root(domain)
    if root and os.path.isdir(root):
        for entry in os.scandir(root):
            if entry.is_dir() and not entry.name.startswith(".") and entry.name not in names:
                names.append(entry.name)
                db.upsert_folder(domain, entry.name, entry.path, "自动发现（根目录现有文件夹）")
    return names


def analyze_paths(paths, domain, with_content=True, commit=True):
    """
    分析一批文件但不移动。paths: 绝对路径列表。
    返回决策列表，每项含 db_id / category / confidence / reason / target_path 预览。
    """
    seen, valid = set(), []
    for p in paths:
        try:
            p = os.path.abspath(p)
        except Exception:
            continue
        if not os.path.isfile(p) or p in seen:
            continue
        seen.add(p)
        valid.append(p)
    if not valid:
        return []

    folders = existing_folders(domain)

    items = []
    for i, p in enumerate(valid):
        items.append({"index": i, "path": p, "name": os.path.basename(p),
                      "brief": extract.brief(p)})

    # 按手动规则 → 本地逻辑规则判定
    results = {}
    for it in items:
        manual = rules.classify_manual(it["path"], domain, prefer=folders)
        if manual:
            results[it["index"]] = manual
        else:
            results[it["index"]] = rules.classify_logic(
                it["path"], domain, with_content=with_content, prefer=folders)

    decisions = []
    for it in items:
        r = results.get(it["index"], {"category": "待分类", "confidence": 0.2,
                                      "reason": "无结果", "mode": "logic"})
        cat = (r.get("category") or "待分类").strip().replace("\\", "").replace("/", "")
        cat = cat[:40] or "待分类"
        if commit:
            fid = db.add_file(it["path"], domain, cat, float(r.get("confidence", 0.5)),
                              str(r.get("reason", ""))[:200], r.get("mode", "logic"), "pending")
        else:
            fid = 0
        decisions.append({
            "id": fid, "index": it["index"], "src": it["path"], "name": it["name"],
            "domain": domain, "category": cat, "confidence": float(r.get("confidence", 0.5)),
            "reason": str(r.get("reason", ""))[:200], "mode": r.get("mode", "logic"),
            "target_path": preview_target(it["path"], domain, cat),
            "selected": True,
        })
    return decisions


def preview_target(src, domain, category):
    """仅预览，不创建目录。"""
    root = target_root(domain, category)
    return os.path.join(root, category, os.path.basename(src))


def target_root(domain, category):
    """返回归档的根目录（调用方会再拼 category 子文件夹）。

    已登记文件夹 f["path"] 即接管目录：接管目录作为归档根目录。
    - 末段就是分类名（如 D:/工作/项目/会议纪要）-> 返回其父目录，
      调用方再拼一次 category，仍落回该分类文件夹，避免重复层级。
    - 末段不是分类名（自定义外部路径）-> 原样作为根目录返回。
    - 没有登记的类别 -> 回退到项目根目录。
    """
    rows = list(db.list_folders(domain)) if domain else []
    if domain:
        seen = {f["name"] for f in rows}
        rows += [f for f in db.list_folders("") if f["name"] not in seen]
    for f in rows:
        if f["name"] == category and f["path"] and os.path.isdir(f["path"]):
            norm = os.path.normpath(f["path"])
            if os.path.basename(norm) == category:
                return os.path.dirname(norm)
            return norm
    return config.domain_root(domain)


def _unique_target(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base}_{i}{ext}") and i < 999:
        i += 1
    return f"{base}_{i}{ext}"


def archive_decisions(decisions, domain, move=True):
    """执行归档：移动（默认）或复制文件到目标文件夹。
    移动归档会登记回退日志，支持误归档一键回退。"""
    done, failed = [], []
    undo_moves = []
    for d in decisions:
        src = d.get("src") or ""
        cat = d.get("category") or "待分类"
        if not os.path.isfile(src):
            failed.append((d.get("name", src), "源文件不存在"))
            continue
        try:
            root = target_root(domain, cat)
            folder = os.path.join(root, cat)
            os.makedirs(folder, exist_ok=True)
            dst = _unique_target(os.path.join(folder, os.path.basename(src)))
            if os.path.abspath(src) == os.path.abspath(dst):
                status = "archived"
            elif move:
                shutil.move(src, dst)
                status = "archived"
            else:
                shutil.copy2(src, dst)
                status = "copied"
            if d.get("id"):
                db.update_file(d["id"], status=status, category=cat, target_path=dst)
            db.upsert_folder(domain, cat, folder, "归档过程中登记")
            done.append({"name": os.path.basename(dst), "src": src, "dst": dst})
            if move and os.path.abspath(src) != os.path.abspath(dst):
                undo_moves.append({"src": src, "dst": dst,
                                   "file_name": os.path.basename(dst), "domain": domain})
        except Exception as e:
            failed.append((d.get("name", src), str(e)))
            if d.get("id"):
                db.update_file(d["id"], status="error", reason=str(e)[:200])
    batch_id = db.add_undo_batch(undo_moves) if undo_moves else None
    if done:
        _async_memory_update(domain)
    return done, failed, batch_id


def archive_paths(paths, domain, decision_map=None, move=True):
    """批量归档：可直接传路径；若提供了预览决策则用其分类。"""
    decisions = []
    for p in paths:
        d = None
        if decision_map:
            d = decision_map.get(os.path.abspath(p))
        if d is None:
            rs = analyze_paths([p], domain)
            d = rs[0] if rs else None
        if d is None:
            d = {"src": os.path.abspath(p), "name": os.path.basename(p),
                 "category": "待分类", "id": 0}
        d = dict(d)
        d["category"] = d.get("category") or "待分类"
        decisions.append(d)
    done, failed, batch_id = archive_decisions(decisions, domain, move=move)
    return done, failed, batch_id


def correct_decision(did, new_category, note=""):
    """人工修正归类，并把纠正沉淀进记忆。"""
    row = db.get_file(did)
    if not row:
        return False
    old = row["category"]
    db.update_file(did, category=new_category, reason=(row["reason"] or "") + f"；人工修正：{old}→{new_category}")
    text = f"文件《{row['file_name']}》由「{old}」改为「{new_category}」" + (f"；说明：{note}" if note else "")
    db.append_correction(row["domain"], text)
    return True


def _async_memory_update(domain):
    """把人工纠正与最近归档决定沉淀为本地记忆摘要，供人工查看与规则学习参考。"""
    try:
        old = db.get_memory(domain, "summary")
        corrections = [c for c in db.get_memory(domain, "correction").splitlines() if c.strip()]
        recent = [f"{r['file_name']}→{r['category']}" for r in db.list_files(status="archived", limit=30)]
        parts = []
        if old and not old.startswith("已清空历史记忆"):
            parts.append(old.strip())
        if corrections:
            parts.append("用户近期纠正：" + "；".join(corrections[-20:]))
        if recent:
            parts.append("最近归档：" + "；".join(recent))
        if parts:
            db.set_memory(domain, "summary", "\n".join(parts)[:4000])
    except Exception:
        pass


def scan_taken_folder(path, domain):
    """接管一个已归类文件夹：登记其一级子目录为分类，并保存路径。"""
    if not path or not os.path.isdir(path):
        return []
    names = []
    for entry in os.scandir(path):
        if entry.is_dir() and not entry.name.startswith("."):
            db.upsert_folder(domain, entry.name, entry.path, "接管：用户指定目录")
            names.append(entry.name)
    return names


def adopt_project_root(domain, path):
    """把现有已归类文件夹设为项目归档根目录：自动接管分类并自动生成规则。

    返回 (分类名列表, 生成规则条数, 学习统计)；路径无效时返回 ([], 0, 空统计)。
    """
    if not path or not os.path.isdir(path):
        return [], 0, {"median": 0, "threshold": 0, "total": 0, "kept": 0, "skipped": []}
    path = os.path.abspath(path)
    p = config.project(domain)
    if p:
        p["root"] = path
        config.save()
    # 更换归档根目录时清掉旧档案与旧通用规则：
    # 预设规则和历史遗留规则会抢走文件、分到用户未指定的文件夹；手动规则仍然保留
    db.delete_folders(domain)
    for source in ("learned", "preset", "ai"):
        db.delete_rules_by_source(domain, source)
    names = scan_taken_folder(path, domain)
    generated, stats = rules.learn_from_folder_offline(path, domain, return_stats=True)
    rules.save_generated_rules(generated, replace_learned=True, domain=domain)
    return names, len(generated), stats


def reset_memory(domain):
    db.set_memory(domain, "correction", "")
    db.set_memory(domain, "summary", "已清空历史记忆，重新从当前规则开始。")
