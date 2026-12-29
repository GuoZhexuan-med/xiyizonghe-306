#!/usr/bin/env python3
"""
clean_biochemistry.py - 批量整理天天师兄《生物化学》讲义格式并严格自检回滚
"""

import sys
import re
import shutil
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import verify_notes
import clean_surgery

VAULT_DIR = TOOLS_DIR.parent
BIOCHEM_DIR = VAULT_DIR / "生物化学"
BACKUP_DIR = Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918")
BACKUP_BIOCHEM_DIR = BACKUP_DIR / "生物化学"

SKIP_MATH_FILES_BIOCHEM = {
    "01_糖代谢与高能化合物.md",
    "07_氨基酸代谢.md",
    "09_核苷酸代谢.md",
    "10_胆色素代谢.md",
    "12_酶.md",
    "13_维生素.md",
    "15_核酸.md",
    "17_转录.md"
}

def clean_biochem_math(text: str, file_name: str) -> str:
    if file_name in SKIP_MATH_FILES_BIOCHEM:
        return text

    def repl(m):
        raw = m.group(1).strip()
        s = raw
        
        for k, v in clean_surgery.GREEK_MAP.items():
            s = re.sub(re.escape(k) + r"\b", v, s)

        s = re.sub(r"\{\s*\\sim\s*\}", "~", s)
        s = s.replace(r"\sim", "~")

        s = re.sub(r"\\mathrm\s*-\s*", "-", s)
        s = re.sub(r"\\mathrm\s*\+\s*", "+", s)

        s = re.sub(r"_\s*\{\s*([0-9+-]+)\s*([a-zA-Z]*)\s*\}", lambda sm: sm.group(1).translate(clean_surgery.SUB_MAP) + sm.group(2), s)
        s = re.sub(r"_\s*([0-9+-])\b", lambda sm: sm.group(1).translate(clean_surgery.SUB_MAP), s)
        s = re.sub(r"_\s*\{\s*([a-zA-Z]+)\s*\}", r"_\1", s)

        s = re.sub(r"\^\s*\{\s*([0-9+-]+)\s*\}", lambda sm: sm.group(1).translate(clean_surgery.SUP_MAP), s)
        s = re.sub(r"\^\s*([0-9+-])\b", lambda sm: sm.group(1).translate(clean_surgery.SUP_MAP), s)

        s = re.sub(r"\\(?:mathrm|mathbf|mathsf|bf)\s*\{([^}]*)\}", r"\1", s)
        s = re.sub(r"\\(?:mathrm|mathbf|mathsf|bf)\b", "", s)

        s = s.replace(r"\downarrow", "↓").replace(r"\uparrow", "↑")
        s = s.replace(r"\rightarrow", "→").replace(r"\to", "→")
        s = s.replace(r"\times", "×").replace(r"\surd", "√")
        s = s.replace(r"\leq", "≤").replace(r"\geq", "≥")
        s = s.replace(r"\approx", "≈")
        s = s.replace(r"\pm", "±").replace(r"\cdot", "·")
        s = s.replace(r"\%", "%")
        s = s.replace(r"\parallel", "||")
        s = s.replace(r"\therefore", "∴")

        s = re.sub(r"(?<!\\dot)\s*\{\s*\}", "→", s)

        while re.search(r"(\d)\s+(\d)", s):
            s = re.sub(r"(\d)\s+(\d)", r"\1\2", s)
        s = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", s)

        s = re.sub(r"\bm\s*m\s*o\s*l\s*/\s*L\b", "mmol/L", s)
        s = re.sub(r"\bm\s*m\s*H\s*g\b", "mmHg", s)
        s = re.sub(r"\bc\s*m\s*H\s*₂\s*O\b", "cmH₂O", s)
        s = re.sub(r"\bμ\s*g\s*/\s*L\b", "μg/L", s)
        s = re.sub(r"\bc\s*m\s*²\b", "cm²", s)

        s = re.sub(r"\s+([₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻])", r"\1", s)

        s = s.replace("{", "").replace("}", "")
        s = re.sub(r"\s+", " ", s).strip()
        s = re.sub(r"^\s*[\.,]\s*", "", s)
        s = re.sub(r"\s*[\.,]\s*$", "", s)

        if "\\" not in s:
            return s
        return f"${s}$"

    return re.sub(r"(?<!\$)\$(?!\$)([^\$\n]+)(?<!\$)\$", repl, text)

def clean_single_file(text: str, file_name: str) -> tuple[str, dict]:
    meta = {
        "promos_removed": 0,
        "watermarks_removed": 0,
        "ocr_fixed": 0,
        "kept_tables": [],
        "converted_tables": 0,
    }

    # 1. 保护 frontmatter
    fm_match = re.match(r"^---\n.*?\n---\n", text, re.DOTALL)
    fm = fm_match.group(0) if fm_match else ""
    body = text[len(fm):]

    # 2. 图片占位符
    if "<!-- image-->" in body:
        body = body.replace("<!-- image-->", "%%原讲义此处有图%%")

    # 3. 推广固定句清理（含 ## Q天天师兄 这类标题级推广）
    promos = [
        r"^#{2,3}\s*Q?\s*天天师[兄兑]\s*$",
        r"Q\s*天天师兄",
        r"微信搜一搜[：:]?天天师兄",
        r"微信搜一搜",
    ]
    for p in promos:
        matches = len(re.findall(p, body, flags=re.M))
        if matches:
            meta["promos_removed"] += matches
            body = re.sub(r"^\s*" + p + r"\s*\n?", "", body, flags=re.M)
            body = re.sub(p, "", body)

    # 4. 水印与 ttsx 清理
    m_td = len(re.findall(r"<td\b[^>]*>\s*(?:天天师兄|天天师兑|ttsx)\s*</td>", body, flags=re.IGNORECASE))
    meta["watermarks_removed"] += m_td
    body = re.sub(r"(<td\b[^>]*>)\s*(?:天天师兄|天天师兑|ttsx)\s*(</td>)", r"\1\2", body, flags=re.IGNORECASE)

    m_op = len(re.findall(r"\\operatorname\s*(?:\{\s*ttsx\s*\}|ttsx\b)", body))
    meta["watermarks_removed"] += m_op
    body = re.sub(r"\\operatorname\s*\{\s*ttsx\s*\}", "", body)
    body = re.sub(r"\\operatorname\s*ttsx\b", "", body)

    m_ttsx = len(re.findall(r"\bttsx\b", body))
    meta["watermarks_removed"] += m_ttsx
    body = re.sub(r"\bttsx\b", "", body)

    m_wm = len(re.findall(r"天天师[兄兑]", body))
    meta["watermarks_removed"] += m_wm
    body = re.sub(r"天天师[兄兑]", "", body)

    # 5. 修复选项点号混入 LaTeX
    body = re.sub(r"([A-E])\s*\$\s*\\mathrm\{\s*\.", lambda m: f"{m.group(1)}." + r"$\mathrm{", body)

    # 6. LaTeX 科学式与符号转换
    body = clean_biochem_math(body, file_name)

    # 7. HTML 表格转 Markdown
    orig_tbl_cnt = len(re.findall(r"<table", body, re.IGNORECASE))
    body, kept_tables = clean_surgery.clean_tables(body)
    new_tbl_cnt = len(re.findall(r"<table", body, re.IGNORECASE))
    meta["converted_tables"] = orig_tbl_cnt - new_tbl_cnt
    meta["kept_tables"] = kept_tables

    # 8. 术语表碎片合并
    body = clean_surgery.merge_glossary_fragments(body)

    # 消除连续多余空行
    body = re.sub(r"\n{3,}", "\n\n", body)

    return fm + body, meta

def run_batch():
    files = sorted(BIOCHEM_DIR.glob("*.md"))
    print(f"=== 开始批量整理《生物化学》讲义共 {len(files)} 篇 ===")

    stats = {
        "passed": 0,
        "failed": 0,
        "tables_converted": 0,
        "tables_kept": 0,
        "watermarks_removed": 0,
        "promos_removed": 0,
    }

    results = []

    for f in files:
        file_name = f.name
        backup_file = BACKUP_BIOCHEM_DIR / file_name
        orig_text = backup_file.read_text(encoding="utf-8")

        new_text, meta = clean_single_file(orig_text, file_name)

        f.write_text(new_text, encoding="utf-8")

        v_res = verify_notes.verify_file(backup_file, f)
        if not v_res["passed"]:
            print(f"[FAIL] {file_name} 验证失败: {v_res['failures']}，回滚！")
            f.write_text(orig_text, encoding="utf-8")
            stats["failed"] += 1
            results.append((file_name, False, v_res))
        else:
            print(f"[PASS] {file_name}")
            stats["passed"] += 1
            stats["tables_converted"] += meta["converted_tables"]
            stats["tables_kept"] += len(meta["kept_tables"])
            stats["watermarks_removed"] += meta["watermarks_removed"]
            stats["promos_removed"] += meta["promos_removed"]
            results.append((file_name, True, meta))

    print("\n=== 生物化学整理统计 ===")
    print(f"成功: {stats['passed']} / {len(files)}")
    print(f"失败: {stats['failed']}")
    print(f"转换表格: {stats['tables_converted']}")
    print(f"保留 HTML 表格: {stats['tables_kept']}")
    print(f"移除水印: {stats['watermarks_removed']}")
    print(f"移除推广句: {stats['promos_removed']}")

    if stats["failed"] > 0:
        sys.exit(1)

if __name__ == "__main__":
    run_batch()
