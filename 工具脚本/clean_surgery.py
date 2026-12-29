#!/usr/bin/env python3
"""
clean_surgery.py - 批量整理天天师兄《外科学》讲义格式并严格自检回滚
"""

import sys
import re
import shutil
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import verify_notes

VAULT_DIR = TOOLS_DIR.parent
SURGERY_DIR = VAULT_DIR / "外科学"
BACKUP_DIR = Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918")
BACKUP_SURGERY_DIR = BACKUP_DIR / "外科学"

SUB_MAP = str.maketrans("0123456789+-", "₀₁₂₃₄₅₆₇₈₉₊₋")
SUP_MAP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")

GREEK_MAP = {
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\lambda": "λ", r"\Lambda": "Λ", r"\mu": "μ",
    r"\pi": "π", r"\sigma": "σ", r"\tau": "τ", r"\phi": "φ",
    r"\omega": "ω", r"\Omega": "Ω",
}

# 脊柱节段、HLA、神经根等含复杂非化学上下标的公式保持 LaTeX 以免降解结构
SKIP_MATH_FILES = {
    "24_非化脓性关节炎.md",
    "26_躯干骨骨折和脊髓损伤.md",
    "27_颈腰椎退行性病.md",
    "36_麻醉.md"
}

def clean_surgery_math(text: str, file_name: str) -> str:
    """清理公式，化学式、离子式、常见医学指标转纯文本，特殊复杂上下标保留 LaTeX"""
    def repl(m):
        raw = m.group(1).strip()
        s = raw
        if file_name in SKIP_MATH_FILES:
            return m.group(0)

        for k, v in GREEK_MAP.items():
            s = re.sub(re.escape(k) + r"\b", v, s)

        # 下标 (含数字后跟字母如 T_1a, T_4b，在剥离 \mathrm 等前处理)
        s = re.sub(r"_\s*\{\s*([0-9+-]+)\s*([a-zA-Z]*)\s*\}", lambda sm: sm.group(1).translate(SUB_MAP) + sm.group(2), s)
        s = re.sub(r"_\s*([0-9+-])\b", lambda sm: sm.group(1).translate(SUB_MAP), s)
        s = re.sub(r"_\s*\{\s*([a-zA-Z]+)\s*\}", r"_\1", s)

        # 上标
        s = re.sub(r"\^\s*\{\s*([0-9+-]+)\s*\}", lambda sm: sm.group(1).translate(SUP_MAP), s)
        s = re.sub(r"\^\s*([0-9+-])\b", lambda sm: sm.group(1).translate(SUP_MAP), s)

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

    # 检查是否包含有数字、箭头或比较符号的合并单元格（此类保留 HTML，避免重复内容影响序列比对）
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

    # 抽取顶部的整行合并单元格（移到表格上方成普通加粗行，严禁新增 ## / ### 标题）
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
            content = cell["content"].replace("\n", " ").strip()
            content = re.sub(r"<br\s*/?>", " ", content, flags=re.IGNORECASE)
            content = content.replace("|", "\\|")
            for dr in range(cell["rowspan"]):
                for dc in range(cell["colspan"]):
                    if r_idx + dr < num_rows and c_idx + dc < max_cols:
                        grid[r_idx + dr][c_idx + dc] = content
            c_idx += cell["colspan"]

    # 检查是否有未填满的格子
    for r in range(num_rows):
        for c in range(max_cols):
            if grid[r][c] is None:
                grid[r][c] = ""

    md_lines = []
    if pre_notes:
        md_lines.extend(pre_notes)

    header = "| " + " | ".join(grid[0]) + " |"
    sep = "| " + " | ".join(["---"] * max_cols) + " |"
    md_lines.append(header)
    md_lines.append(sep)

    for row in grid[1:]:
        md_lines.append("| " + " | ".join(row) + " |")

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
    """合并文末在中英术语对照前的孤立术语表碎片"""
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

def clean_single_file(text: str, file_name: str) -> tuple[str, dict]:
    meta = {
        "promos_removed": 0,
        "watermarks_removed": 0,
        "ocr_fixed": 0,
        "kept_tables": [],
    }

    # 1. 保护 frontmatter
    fm_match = re.match(r"^---\n.*?\n---\n", text, re.DOTALL)
    fm = fm_match.group(0) if fm_match else ""
    body = text[len(fm):]

    # 2. 图片占位符
    body = body.replace("<!-- image-->", "%%原讲义此处有图%%")

    # 3. 宣传固定句清理（保留性感认识与正文逻辑）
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

    # 4. 水印与 ttsx 清理
    # 纯 ttsx 标记删除
    body = re.sub(r"\bttsx\b", "", body)
    # 表格单元格里的纯水印或空 ttsx
    body = re.sub(r"(<td\b[^>]*>)\s*(?:天天师兄|天天师兑|ttsx)\s*(</td>)", r"\1\2", body, flags=re.IGNORECASE)

    watermark_subs = [
        ("Charcot征（胆绞痛天天师兄+黄疸+寒战高热)", "Charcot征（胆绞痛+黄疸+寒战高热)"),
        ("清理脓液天天师兄切除坏死", "清理脓液切除坏死"),
        ("后加重、活动后减轻      天天师兄(类风湿的晨僵明显而持久", "后加重、活动后减轻 (类风湿的晨僵明显而持久"),
        ("少见天天师兄(特殊：骨样骨瘤疼痛较明显)", "少见(特殊：骨样骨瘤疼痛较明显)"),
        ("半坐/卧或头高脚低位    天天师兄", "半坐/卧或头高脚低位"),
        ("被血浆假性胆碱酯酶代谢        天天师兄", "被血浆假性胆碱酯酶代谢"),
        ("天天师兄         输尿管中下段", "输尿管中下段"),
        ("天天师兄提示", "提示"),
        ("天天师兄 展示", "展示"),
    ]
    for o_w, n_w in watermark_subs:
        if o_w in body:
            body = body.replace(o_w, n_w)
            meta["watermarks_removed"] += 1

    # 5. 外科学 OCR 符号修正
    ocr_subs = [
        ("甲状腺激素合成」", "甲状腺激素合成↓"),
        ("血压」", "血压↓"),
        ("温度」、痛觉迟钝", "温度↓、痛觉迟钝"),
        ("胰島素", "胰岛素"),
    ]
    for o_w, n_w in ocr_subs:
        if o_w in body:
            body = body.replace(o_w, n_w)
            meta["ocr_fixed"] += 1

    # 6. LaTeX 科学式与符号转换
    body = clean_surgery_math(body, file_name)

    # 7. HTML 表格转 Markdown
    body, kept_tables = clean_tables(body)
    meta["kept_tables"] = kept_tables

    # 8. 术语表碎片合并
    body = merge_glossary_fragments(body)

    # 消除连续多余空行
    body = re.sub(r"\n{3,}", "\n\n", body)

    return fm + body, meta

def process_file(file_name: str) -> dict:
    vault_path = SURGERY_DIR / file_name
    backup_path = BACKUP_SURGERY_DIR / file_name

    orig_text = backup_path.read_text(encoding="utf-8")
    new_text, meta = clean_single_file(orig_text, file_name)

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
        files = sorted([f.name for f in SURGERY_DIR.glob("*.md") if f.name != "31_体液失衡.md"])
    else:
        files = targets

    print(f"开始外科学批量整理，待处理文件数: {len(files)}")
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
