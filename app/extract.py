"""轻量文件内容抽取：仅用于分类判断，不修改原文件。"""
import os
import re
import zipfile

TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".log", ".json", ".xml",
            ".html", ".htm", ".ini", ".yaml", ".yml", ".py", ".js", ".ts", ".java",
            ".c", ".cpp", ".h", ".sql", ".sh", ".bat", ".ps1", ".rtf"}

MAX_CHARS = 4000


def extract_text(path, max_chars=MAX_CHARS):
    """返回文件前若干字符的文本摘要（失败返回空串），绝不抛异常给调用方。"""
    if not path or not os.path.isfile(path):
        return ""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in TEXT_EXT:
            return _read_text(path, max_chars)
        if ext == ".docx":
            return _read_docx(path, max_chars)
        if ext == ".pdf":
            return _read_pdf(path, max_chars)
        if ext in (".xlsx", ".xlsm"):
            return _read_xlsx(path, max_chars)
    except Exception:
        return ""
    return ""


def _read_text(path, max_chars):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        raw = f.read(min(max_chars * 4 + 200, max(size, 1)))
    for enc in ("utf-8", "gbk", "utf-16", "utf-16-le", "latin-1"):
        try:
            return raw.decode(enc, errors="ignore")[:max_chars]
        except Exception:
            continue
    return ""


def _read_docx(path, max_chars):
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    return _unescape(text)[:max_chars]


def _read_xlsx(path, max_chars):
    parts = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.endswith("sharedStrings.xml")]
        if names:
            xml = z.read(names[0]).decode("utf-8", errors="ignore")
            parts.append(re.sub(r"<[^>]+>", "", xml))
    return _unescape("\n".join(parts))[:max_chars]


def _read_pdf(path, max_chars):
    try:
        from pypdf import PdfReader
    except Exception:
        return ""
    try:
        reader = PdfReader(path)
        out = []
        for page in reader.pages[:5]:
            out.append(page.extract_text() or "")
        return "\n".join(out)[:max_chars]
    except Exception:
        return ""


def _unescape(s):
    return (s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
             .replace("&quot;", '"').replace("&apos;", "'"))


def brief(path, n=600):
    """给 AI 用的短摘要：文件名 + 内容片段"""
    name = os.path.basename(path)
    text = extract_text(path, n)
    text = re.sub(r"\s+", " ", text).strip()
    return f"文件名：{name}\n内容摘要：{text}" if text else f"文件名：{name}\n内容摘要：（无可读文本）"
