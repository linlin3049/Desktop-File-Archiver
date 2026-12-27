"""规则模型 / 预设规则 / 逻辑匹配 / 从现有文件夹离线学习规则"""
import collections
import os
import re

from . import db, extract

STOPWORDS = set("""的 了 和 与 及 在 是 有 为 我 你 他 她 它 们 这 那 个 些 中 上 下 里 外 前 后
新 旧 最 大 小 多 少 第 一 二 三 四 五 六 七 八 九 十 年 月 日 号 时 分 秒 版 副本 备份 最终
最终版 新建 文件 文档 资料 图片 照片 截图 未命名 无标题 拷贝 复件 扫描 打印 归档 整理
2020 2021 2022 2023 2024 2025 2026 2027 2028""".split())

# 用于把后缀词与中文关键词分开成「纯后缀规则」和「纯关键词规则」，绝不混在同一条
EXT_WORDS = set("""doc docm docx dotx xls xlsx xlsm xlsb csv tsv et ppt pptx pptm pps
pdf txt md rtf odt odp ods wps dps ofd epub mobi azw3
jpg jpeg png gif bmp webp svg heic tif tiff raw
zip rar 7z tar gz tgz bz2 xz iso
mp3 wav m4a aac flac wma mp4 mov avi mkv wmv
py js ts java go rs sql sh bat ps1 ipynb html htm css json xml yaml yml
exe msi apk ipa dmg url lnk msg eml""".split())

# (分类, 匹配类型, 表达式, 优先级, 备注)
# 通用预设同样遵守「纯关键词或纯后缀，绝不混杂」的长期规定
PRESET_WORK = [
    ("会议纪要", "keyword", "会议纪要|例会|纪要", 20, "通用预设：会议记录"),
    ("合同协议", "keyword", "合同|协议|签约", 20, "通用预设：合同与协议"),
    ("发票报销", "keyword", "发票|报销|差旅", 20, "通用预设：票据与报销"),
    ("通知公告", "keyword", "通知|公告|通报", 20, "通用预设：通知公告"),
    ("图片素材", "ext", ".jpg,.jpeg,.png,.gif,.bmp,.webp,.svg", 8, "通用预设：图片与截图"),
    ("压缩归档", "ext", ".zip,.rar,.7z,.tar,.gz", 8, "通用预设：压缩包"),
]

PRESET_PERSONAL = [
    ("证件资料", "keyword", "身份证|护照|户口|社保|驾驶证|证书", 20, "通用预设：证件与证明"),
    ("账单理财", "keyword", "账单|流水|工资|理财|对账", 20, "通用预设：账目与理财"),
    ("旅行出行", "keyword", "机票|高铁|行程|酒店|旅行", 20, "通用预设：旅行出行"),
    ("学习资料", "keyword", "教程|课程|笔记|考试|教材", 20, "通用预设：学习与考试"),
    ("照片影像", "ext", ".jpg,.jpeg,.png,.heic,.raw,.mp4,.mov", 8, "通用预设：照片与视频"),
    ("压缩归档", "ext", ".zip,.rar,.7z,.tar,.gz", 8, "通用预设：压缩包"),
]

PRESETS = {"work": PRESET_WORK, "personal": PRESET_PERSONAL}


def seed_presets():
    """为新装的空白项目初始化几条通用预设规则；已接管/已有规则的项目不注入。"""
    from . import config
    for p in config.projects():
        domain = p["id"]
        # 仅给「未开启=跳过」「已有规则或已接管文件夹=跳过」的空白可见项目预设，
        # 避免未启用的分类混进当前项目的规则表与判定
        if (not config.is_visible(domain)
                or db.list_rules(domain)
                or db.list_folders(domain)):
            continue
        for cat, mt, pattern, prio, note in PRESETS.get(domain, PRESET_WORK):
            db.add_rule(domain, cat, mt, pattern, prio, source="preset", note=note)
        if not db.get_memory(domain, "summary"):
            db.set_memory(domain, "summary",
                          "初始状态：尚无历史归档记录。已预置几条通用规则，"
                          "接管目录后会自动改用该目录的学习规则。")


def _split_patterns(p):
    return [x.strip() for x in re.split(r"[|｜,，;；]", p) if x.strip()]


def rule_policy():
    """自动规则生成长期遵守的规定（持久化于 config.json）。"""
    from . import config
    return config.rule_policy()


def enforce_rule_policy(rows):
    """自动规则生成的统一出口：记住「要么纯关键词，要么纯后缀」的规定。

    后缀词允许作为关键词候选，但绝不与中文关键词混在同一条规则里；
    纯后缀规则只保留跨分类独占的后缀，避免多个分类争抢同格式文件。
    """
    pol = rule_policy()
    if not pol.get("split_keyword_and_suffix", True):
        return list(rows)
    items = [dict(r) for r in rows]
    suffix_owners = collections.defaultdict(set)
    if pol.get("unique_suffix_only", True):
        for r in items:
            if r.get("source") == "learned" and r.get("match_type") == "keyword":
                for w in _split_patterns(r.get("pattern", "")):
                    if w.lower() in EXT_WORDS:
                        suffix_owners[w.lower()].add(r.get("category"))
    out = []
    for r in items:
        if r.get("source") != "learned" or r.get("match_type") != "keyword":
            out.append(r)
            continue
        words = _split_patterns(r.get("pattern", ""))
        kws = [w for w in words if w.lower() not in EXT_WORDS]
        sufs = [w for w in words if w.lower() in EXT_WORDS]
        if kws and sufs:
            kw = dict(r)
            kw["pattern"] = "|".join(kws)
            kw["priority"] = 20
            kw["note"] = (r.get("note", "") + "（纯关键词）").strip()
            out.append(kw)
            if (not pol.get("unique_suffix_only", True)
                    or all(len(suffix_owners[s.lower()]) == 1 for s in sufs)):
                sf = dict(r)
                sf["pattern"] = "|".join(sufs)
                sf["priority"] = 8
                sf["note"] = (r.get("note", "") + "（纯后缀）").strip()
                out.append(sf)
        elif (sufs and pol.get("unique_suffix_only", True)
              and any(len(suffix_owners[s.lower()]) > 1 for s in sufs)):
            continue
        else:
            out.append(r)
    return out


def match_rule(rule, name, text):
    """返回 (是否命中, 得分, 依据)。"""
    mt = rule["match_type"]
    pat = rule["pattern"] or ""
    low_name = (name or "").lower()
    low_text = (text or "").lower()
    if mt == "ext":
        exts = [e if e.startswith(".") else "." + e for e in _split_patterns(pat)]
        if os.path.splitext(name)[1].lower() in [e.lower() for e in exts]:
            return True, 3, f"扩展名匹配（{os.path.splitext(name)[1].lower()}）"
    elif mt == "keyword":
        words = _split_patterns(pat)
        hits = [w for w in words if w.lower() in low_name]
        if not hits:
            hits = [w for w in words if w.lower() in low_text]
        if hits:
            return True, 10 + min(len(hits), 5), "命中关键词：" + "、".join(hits[:3])
    elif mt == "content":
        words = _split_patterns(pat)
        hits = [w for w in words if w.lower() in low_text]
        if hits:
            return True, 8 + min(len(hits), 4), "内容命中：" + "、".join(hits[:3])
    elif mt == "regex":
        try:
            if re.search(pat, name, re.I) or re.search(pat, text or "", re.I):
                return True, 12, "正则命中"
        except re.error:
            pass
    return False, 0, ""


def classify_logic(path, domain, with_content=True, prefer=None, sources=None):
    """单文件逻辑分类。prefer 为已有文件夹名集合，命中时轻微加分，实现优先复用旧文件夹。
    sources: 限定规则来源集合（如 {'user'} 只跑用户手动规则）；为空表示全部规则。"""
    name = os.path.basename(path)
    text = extract.extract_text(path) if with_content else ""
    prefer = set(prefer or [])
    # 全局规则（domain=''）对所有项目生效，再叠当前项目规则
    rows = list(db.list_rules("", enabled_only=True)) if domain else []
    seen = {r["id"] for r in rows}
    rows += [r for r in db.list_rules(domain, enabled_only=True) if r["id"] not in seen]
    pol = rule_policy()
    best = None
    for r in rows:
        if sources and r.get("source") not in sources:
            continue
        # 历史遗留的混杂学习规则也按持久规定执行：只用纯关键词部分匹配
        if (r.get("source") == "learned" and r["match_type"] == "keyword"
                and pol.get("split_keyword_and_suffix", True)):
            words = _split_patterns(r.get("pattern", ""))
            has_kw = any(w.lower() not in EXT_WORDS for w in words)
            has_suf = any(w.lower() in EXT_WORDS for w in words)
            if has_kw and has_suf:
                r = dict(r)
                r["pattern"] = "|".join(w for w in words if w.lower() not in EXT_WORDS)
        # 从文件名学习出的关键词只匹配文件名：拿去匹配长正文会把无关文件抢到别的分类
        match_text = "" if (r.get("source") == "learned"
                            and r["match_type"] == "keyword") else text
        ok, score, why = match_rule(r, name, match_text)
        if ok:
            score += (r["priority"] or 0) / 100.0
            if r["category"] in prefer:
                score += 1.5
                why += "（已有文件夹，优先）"
            if best is None or score > best[0]:
                best = (score, r["category"], why)
    if best:
        score, cat, why = best
        return {"category": cat, "confidence": min(0.98, 0.55 + score / 120.0),
                "reason": why, "mode": "logic"}
    return {"category": "待分类", "confidence": 0.25, "reason": "未命中任何规则", "mode": "logic"}


def classify_manual(path, domain, prefer=None):
    """仅用「用户手动规则」(source='user') 判定；命中返回 dict，未命中返回 None。
    用户手动规则优先判定：命中即采用，不再走普通规则。"""
    r = classify_logic(path, domain, with_content=False, prefer=prefer, sources={"user"})
    if r and r.get("category") and r["category"] != "待分类":
        r = dict(r)
        r["mode"] = "user"
        r["reason"] = "用户手动规则｜" + r.get("reason", "")
        return r
    return None


def _tokens(name):
    """从文件名抽中文词组/英文单词（含后缀词），长中文串额外拆成 2~4 字片段。
    后缀词允许作为关键词候选，但生成规则时会与中文词分开成「纯后缀」规则。"""
    parts = re.findall(r"[\u4e00-\u9fa5]{2,12}|[A-Za-z][A-Za-z0-9_-]{2,20}", name or "")
    out = []
    for p in parts:
        low = p.lower()
        if low in STOPWORDS or p in STOPWORDS or len(p) < 2:
            continue
        if re.fullmatch(r"\d+", p):
            continue
        out.append(p)
        if re.fullmatch(r"[\u4e00-\u9fa5]+", p) and len(p) > 4:
            for n in (2, 3, 4):
                for i in range(len(p) - n + 1):
                    seg = p[i:i + n]
                    if seg not in STOPWORDS and seg not in out:
                        out.append(seg)
    return out


def _median(values):
    """中位数：偶数个取中间两数均值。用中位数而非平均数，避免个别大分组抬高阈值。"""
    if not values:
        return 0
    s = sorted(values)
    n = len(s)
    return (s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)


def learn_from_folder_offline(root, domain, min_count=2, max_per_folder=16, return_stats=False):
    """
    扫描一个已经归类好的根目录（其一级子文件夹即分类），离线生成关键词规则。

    用「中位数」判断分组是否有意义：先统计每个一级文件夹的文件数，取中位数 M，
    有效阈值 T = max(min_count, ceil(M * 0.5))。样本数低于 T 的文件夹视为碎片分组
    （典型是「一个文件一个文件夹」），不为其生成关键词规则——否则从单个文件抽出的
    词会被当成强特征，污染后续分类。碎片文件夹仍登记档案，方便手动指定归档。

    return_stats=True 时返回 (规则列表, 统计信息)，否则只返回规则列表（向后兼容）。
    """
    if not root or not os.path.isdir(root):
        return ([], _empty_stats()) if return_stats else []
    import math

    # 第一遍：收集每个文件夹的文件列表与样本数
    entries = []
    for entry in sorted(os.scandir(root), key=lambda e: e.name):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        try:
            files = [f for f in os.scandir(entry.path) if f.is_file()]
        except Exception:
            files = []
        entries.append((entry, files, len(files)))

    median_count = _median([n for _, _, n in entries])
    threshold = max(min_count, int(math.ceil(median_count * 0.5)))

    # 第二遍：统计每个文件夹的候选词、文件夹名专属词与词跨文件夹出现次数
    per_folder = []
    doc_freq = collections.Counter()
    own_word = collections.defaultdict(set)
    for entry, files, samples in entries:
        folder = entry.name
        counter = collections.Counter()
        for f in files[:200]:
            for t in set(_tokens(f.name)):
                counter[t] += 1
        # 文件夹名本身是强特征：整名永远专属；顿号/逗号拆出的子词若跨文件夹通用则不加权
        own_full = {folder} if folder.lower() not in EXT_WORDS else set()
        own_parts = [x.strip() for x in re.split(r"[、,，;；/\s]+", folder)
                     if len(x.strip()) >= 2 and x.strip().lower() not in EXT_WORDS]
        for w in own_full | set(own_parts):
            counter[w] += max(min_count + 1, samples // 2)
            own_word[w].add(folder)
        for w in counter:
            doc_freq[w] += 1
        per_folder.append((entry, files, samples, counter, own_full))

    generated = []
    skipped = []
    kept = 0
    for entry, files, samples, counter, own_full in per_folder:
        folder = entry.name
        # 无论是否学习，都登记文件夹档案（手动指定归档时仍可见）
        db.upsert_folder(domain, folder, entry.path,
                         f"从现有目录学习：{samples} 个样本文件")

        # 中位数判断：样本数低于阈值的碎片分组，跳过规则学习
        if samples < threshold:
            skipped.append({"name": folder, "samples": samples})
            continue
        kept += 1

        # 跨文件夹通用词一律剔除（关于/通知/安全/公司/doc/方案 会把文件抢到别的分类）
        words = []
        for w, c in counter.most_common(80):
            if c < min_count or len(w) < 2:
                continue
            if w not in own_full and (doc_freq[w] > 1 or len(own_word.get(w, ())) > 1):
                continue
            words.append(w)
        # 文件夹整名优先，其次是覆盖样本更多的词，词长作次级加权
        words.sort(key=lambda w: (w in own_full, counter[w], len(w)), reverse=True)
        # 后缀词允许作为关键词，但绝不与中文关键词混在同一条规则里：
        # 要么纯关键词，要么纯后缀（且纯后缀只在该后缀跨文件夹唯一时生成）
        kw_words = [w for w in words if w.lower() not in EXT_WORDS][:max_per_folder]
        suffix_words = [w for w in words if w.lower() in EXT_WORDS][:max_per_folder]
        if kw_words:
            generated.append({"domain": domain, "category": folder, "match_type": "keyword",
                              "pattern": "|".join(kw_words), "priority": 20, "source": "learned",
                              "note": f"从 {folder} 目录的 {samples} 个文件学习生成"})
        if suffix_words:
            generated.append({"domain": domain, "category": folder, "match_type": "keyword",
                              "pattern": "|".join(suffix_words), "priority": 8, "source": "learned",
                              "note": f"从 {folder} 目录独占的文件后缀学习生成"})

    generated = enforce_rule_policy(generated)
    stats = {"median": median_count, "threshold": threshold, "total": len(entries),
             "kept": kept, "skipped": skipped}
    if return_stats:
        return generated, stats
    return generated


def _empty_stats():
    return {"median": 0, "threshold": 0, "total": 0, "kept": 0, "skipped": []}


def save_generated_rules(rules, replace_learned=True, domain=None):
    from . import config
    rules = enforce_rule_policy(rules)
    targets = [domain] if domain else [p["id"] for p in config.projects()]
    for d in targets:
        if replace_learned:
            db.delete_rules_by_source(d, "learned")
    for r in rules:
        db.add_rule(r.get("domain", "work"), r["category"], r["match_type"], r["pattern"],
                    int(r.get("priority", 15)), source=r.get("source", "learned"),
                    note=r.get("note", ""))
    return len(rules)
