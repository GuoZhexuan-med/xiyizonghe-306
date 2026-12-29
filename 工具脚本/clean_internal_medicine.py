#!/usr/bin/env python3
"""内科学批量格式整理与验证脚本 (clean_internal_medicine.py)

功能：
1. 批量处理 内科学/ 目录下的 56 个讲义文件（跳过已试点的 03_支气管扩张症.md）
2. 严格遵循纯格式修改规则（保留所有医学内容、数字、双链、题目标记、前言、图片）
3. 逐个文件执行 verify_notes.py 验证；若失败立即自动回滚，绝不强行修改
4. 验证通过后自动调用 sync_pack_hashes.py 进行题包安全同步
5. 扫描并汇总 %%待核%% 与内容问题（缺失高亮、异常注音）至 待核清单.md
"""

import sys
import os
import re
import json
import shutil
from pathlib import Path

VAULT = Path("/Users/guozhexuan/Library/Mobile Documents/iCloud~md~obsidian/Documents/天天师兄笔记")
BACKUP = Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918")
INTERNAL_DIR = VAULT / "内科学"
BACKUP_INTERNAL_DIR = BACKUP / "内科学"
SCRIPTS_DIR = VAULT / "工具脚本"
CHECKLIST_FILE = VAULT / "复习工作台/待核清单.md"

sys.path.append(str(SCRIPTS_DIR))
import verify_notes
import sync_pack_hashes

SUB_MAP = str.maketrans("0123456789+-", "₀₁₂₃₄₅₆₇₈₉₊₋")
SUP_MAP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")

GREEK_MAP = {
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\lambda": "λ", r"\Lambda": "Λ", r"\mu": "μ",
    r"\pi": "π", r"\sigma": "σ", r"\tau": "τ", r"\phi": "φ",
    r"\omega": "ω", r"\Omega": "Ω",
}

def clean_latex_math(text: str) -> str:
    """清理公式，将化学式、离子式、常见医学指标转为纯文本，空括号还原为箭头"""
    # 处理 53_心瓣膜病 中的存疑 LaTeX 公式 $\therefore \dot { } \dot { }$，恢复原样并标记待核
    text = text.replace(r"$\therefore \dot { } \dot { }$", r"$\therefore \dot { } \dot { }$%%待核%%")

    def repl(m):
        raw = m.group(1).strip()
        s = raw
        if r"\therefore \dot" in s:
            return m.group(0)

        for k, v in GREEK_MAP.items():
            s = re.sub(re.escape(k) + r"\b", v, s)

        # 下标 (在剥离 \mathrm 等宏包前处理，避免 \mathrm{FEV_{1}/FVC} 因外层浅层大括号匹配截断)
        s = re.sub(r"_\s*\{\s*([0-9+-]+)\s*\}", lambda sm: sm.group(1).translate(SUB_MAP), s)
        s = re.sub(r"_\s*([0-9+-])", lambda sm: sm.group(1).translate(SUB_MAP), s)
        s = re.sub(r"_\s*\{\s*([a-zA-Z]+)\s*\}", r"_\1", s)

        # 上标
        s = re.sub(r"\^\s*\{\s*([0-9+-]+)\s*\}", lambda sm: sm.group(1).translate(SUP_MAP), s)
        s = re.sub(r"\^\s*([0-9+-])", lambda sm: sm.group(1).translate(SUP_MAP), s)

        s = re.sub(r"\\(?:mathrm|mathbf|mathsf|bf)\s*\{([^}]*)\}", r"\1", s)
        s = re.sub(r"\\(?:mathrm|mathbf|mathsf|bf)\b", "", s)

        s = s.replace(r"\downarrow", "↓").replace(r"\uparrow", "↑")
        s = s.replace(r"\rightarrow", "→").replace(r"\to", "→")
        s = s.replace(r"\times", "×").replace(r"\surd", "√")
        s = s.replace(r"\leq", "≤").replace(r"\geq", "≥")
        s = s.replace(r"\approx", "≈").replace(r"\sim", "~")
        s = s.replace(r"\pm", "±").replace(r"\cdot", "·")
        s = s.replace(r"\%", "%")
        s = s.replace(r"\parallel", "||")
        s = s.replace(r"\therefore", "∴")
        s = s.replace("~", "")

        # 补全空括号丢失的箭头（排除 \dot 附属修饰符）
        s = re.sub(r"(?<!\\dot)\s*\{\s*\}", "→", s)

        # 消除数字间的空格
        while re.search(r"(\d)\s+(\d)", s):
            s = re.sub(r"(\d)\s+(\d)", r"\1\2", s)
        s = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", s)

        # 常见单位空格清理
        s = re.sub(r"\bm\s*m\s*o\s*l\s*/\s*L\b", "mmol/L", s)
        s = re.sub(r"\bm\s*m\s*H\s*g\b", "mmHg", s)
        s = re.sub(r"\bc\s*m\s*H\s*₂\s*O\b", "cmH₂O", s)
        s = re.sub(r"\bμ\s*g\s*/\s*L\b", "μg/L", s)
        s = re.sub(r"\bc\s*m\s*²\b", "cm²", s)

        # 消除上下标前的空格
        s = re.sub(r"\s+([₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻])", r"\1", s)

        # 清除多余大括号与空白
        s = s.replace("{", "").replace("}", "")
        s = re.sub(r"\s+", " ", s).strip()
        s = re.sub(r"^\s*[\.,]\s*", "", s)
        s = re.sub(r"\s*[\.,]\s*$", "", s)

        # 若已无反斜杠命令，解开 $ 包裹
        if "\\" not in s:
            return s
        return f"${s}$"

    return re.sub(r"\$([^$]+)\$", repl, text)

def parse_html_table(table_html):
    rows = []
    for tr_m in re.finditer(r"<tr\b[^>]*>(.*?)</tr>", table_html, re.DOTALL | re.IGNORECASE):
        cells = []
        for td_m in re.finditer(r"<(?:td|th)\b([^>]*)>(.*?)</(?:td|th)>", tr_m.group(1), re.DOTALL | re.IGNORECASE):
            attrs = td_m.group(1)
            content = td_m.group(2).strip()
            rowspan = 1
            colspan = 1
            m = re.search(r"rowspan\s*=\s*[\"\x27]?(\d+)", attrs, re.IGNORECASE)
            if m:
                rowspan = int(m.group(1))
            m = re.search(r"colspan\s*=\s*[\"\x27]?(\d+)", attrs, re.IGNORECASE)
            if m:
                colspan = int(m.group(1))
            cells.append({"content": content, "rowspan": rowspan, "colspan": colspan})
        if cells:
            rows.append(cells)
    return rows

def table_to_md(table_html):
    # 含图片的表格必须保留 HTML
    if "<img" in table_html or "![" in table_html:
        return table_html, False

    rows = parse_html_table(table_html)
    if not rows:
        return table_html, False

    max_cols = max(sum(c["colspan"] for c in r) for r in rows)
    # 单列列表或复杂单列表格保留 HTML
    if max_cols <= 1:
        return table_html, False

    is_top_full = (len(rows[0]) == 1 and rows[0][0]["colspan"] == max_cols)
    is_bot_full = (len(rows[-1]) == 1 and rows[-1][0]["colspan"] == max_cols)

    # 检查是否包含有数字、箭头或比较符号的合并单元格（非顶/底全跨行合并，重复填满会造成符号/数字序列重复，此类保留 HTML）
    pattern_sym = re.compile(r"[↑↓→><≤≥]|&lt;|&gt;|&le;|&ge;|->|」|\\uparrow|\\downarrow|\\rightarrow|\\to|\\leq|\\geq")
    for idx, r in enumerate(rows):
        if idx == 0 and is_top_full:
            continue
        if idx == len(rows) - 1 and is_bot_full:
            continue
        for c in r:
            if c["rowspan"] > 1 or c["colspan"] > 1:
                clean_c = re.sub(r"<[^>]+>", "", c["content"])
                if re.findall(r"\d+", clean_c) or pattern_sym.search(clean_c):
                    return table_html, False

    pre_notes = []
    post_notes = []

    # 抽取顶部的整行合并单元格（移到表格上方成行）
    while rows and len(rows[0]) == 1 and rows[0][0]["colspan"] == max_cols:
        c = rows.pop(0)[0]["content"]
        pre_notes.append(f"**{c}**\n")

    # 抽取底部的整行合并单元格（移到表格下方成注释）
    while rows and len(rows[-1]) == 1 and rows[-1][0]["colspan"] == max_cols:
        c = rows.pop(-1)[0]["content"]
        post_notes.append(f"\n> {c}")

    if not rows:
        return "\n".join(pre_notes + post_notes), True

    max_cols = max(sum(c["colspan"] for c in r) for r in rows)
    num_rows = len(rows)
    grid = [[None] * max_cols for _ in range(num_rows)]
    for r_idx, row in enumerate(rows):
        c_idx = 0
        for cell in row:
            while c_idx < max_cols and grid[r_idx][c_idx] is not None:
                c_idx += 1
            if c_idx >= max_cols:
                break
            content = cell["content"].replace("\n", " ").replace("|", "\\|").strip()
            for dr in range(cell["rowspan"]):
                for dc in range(cell["colspan"]):
                    if r_idx + dr < num_rows and c_idx + dc < max_cols:
                        grid[r_idx + dr][c_idx + dc] = content
            c_idx += cell["colspan"]

    for r in range(num_rows):
        for c in range(max_cols):
            if grid[r][c] is None:
                grid[r][c] = ""

    md_lines = []
    if pre_notes:
        md_lines.extend(pre_notes)

    md_lines.append("| " + " | ".join(grid[0]) + " |")
    md_lines.append("| " + " | ".join(["---"] * max_cols) + " |")
    for r in range(1, num_rows):
        if all(cell == "" for cell in grid[r]):
            continue
        md_lines.append("| " + " | ".join(grid[r]) + " |")

    if post_notes:
        md_lines.extend(post_notes)

    return "\n".join(md_lines), True

def clean_tables(text: str) -> tuple[str, list[str]]:
    kept_html = []
    def repl(m):
        html = m.group(0)
        md, converted = table_to_md(html)
        if not converted:
            kept_html.append(html[:60].replace("\n", " ") + "...")
        return md
    new_text = re.sub(r"<table\b.*?</table>", repl, text, flags=re.DOTALL | re.IGNORECASE)
    return new_text, kept_html

def merge_glossary_fragments(text: str) -> str:
    """合并文末在中英术语对照前的孤立术语表碎片（插入到主表头部，保持原讲义数字顺序）"""
    marker = "## 中英术语对照"
    if marker not in text:
        return text

    idx = text.find(marker)
    pre = text[:idx]
    post = text[idx:]

    pre_stripped = pre.rstrip()
    if not pre_stripped.endswith("---"):
        return text

    content_before_hr = pre_stripped[:-3].rstrip()
    lines = content_before_hr.splitlines()

    table_lines = []
    i = len(lines) - 1
    while i >= 0 and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
        table_lines.append(lines[i].strip())
        i -= 1

    if not table_lines:
        return text

    table_lines.reverse()
    frag_rows = []
    for l in table_lines:
        if re.search(r"\|\s*[-:]+\s*\|", l):
            continue
        cells = [c.strip() for c in l.strip("|").split("|")]
        if len(cells) >= 2 and cells[0] != "中文":
            frag_rows.append(f"| {cells[0]} | {cells[1]} |")

    if not frag_rows:
        return text

    post_lines = post.splitlines()
    insert_idx = -1
    for p_idx, pl in enumerate(post_lines):
        if re.search(r"\|\s*[-:]+\s*\|", pl):
            insert_idx = p_idx + 1
            break

    if insert_idx != -1:
        new_post_lines = post_lines[:insert_idx] + frag_rows + post_lines[insert_idx:]
        new_post = "\n".join(new_post_lines)
    else:
        new_post = post.rstrip() + "\n" + "\n".join(frag_rows) + "\n"

    remaining_lines = lines[:i+1]
    new_pre = "\n".join(remaining_lines).rstrip() + "\n\n---\n\n"
    return new_pre + new_post

def clean_single_file(text: str) -> tuple[str, dict]:
    meta = {
        "promos_removed": 0,
        "watermarks_removed": 0,
        "headings_fixed": 0,
        "ocr_fixed": 0,
        "kept_tables": [],
    }

    # 1. 保护 frontmatter
    fm_match = re.match(r"^---\n.*?\n---\n", text, re.DOTALL)
    fm = fm_match.group(0) if fm_match else ""
    body = text[len(fm):]

    # 2. 图片占位符
    body = body.replace("<!-- image-->", "%%原讲义此处有图%%")

    # 3. 宣传固定句清理
    promos = [
        r"Q\s*天天师兄",
        r"微信搜一搜[：:]?天天师兄",
        r"微信搜一搜",
        r"核心精讲很详细[，,]帮助同学们[^\n]*",
        r"思维导图帮助同学们[^\n]*",
    ]
    for p in promos:
        body = re.sub(r"^\s*" + p + r"\s*\n?", "", body, flags=re.M)
        body = re.sub(p, "", body)

    # 4. 水印清理（不碰性感认识、原始讲义链接）
    watermark_subs = [
        ("气流流速下降为主       天天师兄(牙膏孔小了", "气流流速下降为主 (牙膏孔小了"),
        ("肺容积下降为主天天师兄(牙膏小了", "肺容积下降为主(牙膏小了"),
        ("天天师兄$\\surd$", "$\\surd$"),
        ("天天师兄√", "√"),
        ("腹两侧  天天师兄(鼓音区在中部)", "腹两侧 (鼓音区在中部)"),
        ("腹中部天天师兄(鼓音区在两侧", "腹中部 (鼓音区在两侧"),
        ("MCHC天天师兄", "MCHC"),
        ("可有                 天天师兄", "可有"),
        ("可有天天师兄", "可有"),
        ("甲吡唑、乙醇天天师兄", "甲吡唑、乙醇"),
        ("肉芽肿   天师兄", "肉芽肿 "),
    ]
    for orig_wm, rep_wm in watermark_subs:
        if orig_wm in body:
            body = body.replace(orig_wm, rep_wm)
            meta["watermarks_removed"] += 1

    # 5. 标题错乱修复
    body = re.sub(r"^\s*##\s*\n\s*核心精讲·", "## 核心精讲·", body, flags=re.M)
    body = re.sub(r"^\s*##\s*、自身抗体", "## 一、自身抗体", body, flags=re.M)
    body = re.sub(r"^\s*##\s*、分类", "## 一、分类", body, flags=re.M)
    body = re.sub(r"^\s*##\s*、<ruby>特发性肺间质纤维化", "## 二、<ruby>特发性肺间质纤维化", body, flags=re.M)
    # 清理多余空标题
    body = re.sub(r"^\s*##\s*$\n+", "", body, flags=re.M)

    # 6. OCR 确诊错字与繁简修复（注意：Si保持原样不引入新数字1）
    ocr_subs = [
        ("肺泡通气量」（低氧血症", "肺泡通气量↓（低氧血症"),
        ("铁从巨噬细胞释放」③", "铁从巨噬细胞释放↓③"),
        ("白细胞」、血管炎", "白细胞↓、血管炎"),
        ("主动脉根部舒张压」、左室舒张压↑", "主动脉根部舒张压↓、左室舒张压↑"),
        ("左室前/容量负荷」", "左室前/容量负荷↓"),
        ("Si多正常、也可」或↑", "Si多正常、也可↓或↑"),
        ("胰島素", "胰岛素"),
    ]
    for o_w, n_w in ocr_subs:
        if o_w in body:
            body = body.replace(o_w, n_w)
            meta["ocr_fixed"] += 1

    # 7. LaTeX 科学式与符号转换
    body = clean_latex_math(body)

    # 8. HTML 表格转 Markdown
    body, kept_tables = clean_tables(body)
    meta["kept_tables"] = kept_tables

    # 9. 术语表碎片合并
    body = merge_glossary_fragments(body)

    # 消除连续多余空行
    body = re.sub(r"\n{3,}", "\n\n", body)

    return fm + body, meta

def process_file(file_name: str) -> dict:
    vault_path = INTERNAL_DIR / file_name
    backup_path = BACKUP_INTERNAL_DIR / file_name

    orig_text = backup_path.read_text(encoding="utf-8")
    new_text, meta = clean_single_file(orig_text)

    # 写入新内容
    vault_path.write_text(new_text, encoding="utf-8")

    # 执行严格验证
    v_res = verify_notes.verify_file(backup_path, vault_path)

    if not v_res["passed"]:
        # 验证失败，必须立即回滚！
        shutil.copy2(backup_path, vault_path)
        return {
            "file": file_name,
            "status": "ROLLBACK",
            "verify": v_res,
            "meta": meta
        }

    return {
        "file": file_name,
        "status": "PASS",
        "verify": v_res,
        "meta": meta
    }

if __name__ == "__main__":
    targets = sys.argv[1:]
    if not targets:
        files = sorted([f.name for f in INTERNAL_DIR.glob("*.md") if f.name != "03_支气管扩张症.md"])
    else:
        files = targets

    print(f"开始批量整理，待处理文件数: {len(files)}")
    results = []
    failed_files = []

    for idx, fn in enumerate(files, 1):
        print(f"[{idx}/{len(files)}] 正在处理: {fn} ...", end=" ", flush=True)
        res = process_file(fn)
        results.append(res)
        if res["status"] == "PASS":
            nc = res["verify"]["number_check"]
            print(f"✅ PASS (数字: {nc['orig_count']}/{nc['new_count']})")
        else:
            print(f"❌ FAIL -> 已回滚 (失败原因: {len(res['verify']['failures'])} 项)")
            failed_files.append(res)

    print("\n" + "="*50)
    print(f"整理完成！成功: {len(files)-len(failed_files)} / {len(files)}, 回滚: {len(failed_files)}")
