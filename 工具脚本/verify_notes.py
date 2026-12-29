#!/usr/bin/env python3
"""天天师兄讲义整理版验证脚本
遵循用户需求五大验证规则：
1. 所有数字按出现顺序比对，必须完全一致。比对前先把上下标数字（₃、² 等）归一化成普通数字。有任何差异即判为失败。
2. 去掉格式符号后，比对全部中文字符，列出每一处被删除或改动的文字。只允许出现第二部分列出的那几类删除，以及已报告的 OCR 修正。
3. 统计 ==高亮==、[[双链]]、真题条目、图片引用的数量，对比修改前后。图片引用减少的，逐条列出文件名和去掉的理由。
验证不通过的文件，从备份回滚，不要强行修好。
"""

import sys
import re
import difflib
from pathlib import Path
from collections import Counter

SUB_DIGITS_MAP = str.maketrans('0123456789+-', '₀₁₂₃₄₅₆₇₈₉₊₋')
SUP_DIGITS_MAP = str.maketrans('0123456789+-', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻')
SUB_MAP = str.maketrans('₀₁₂₃₄₅₆₇₈₉', '0123456789')
SUP_MAP = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')

def strip_markup(text: str) -> str:
    """去除 HTML 标签、注释和 Obsidian 内部标记，保留内容文本"""
    # HTML 标签替换为空格以防前后单词/数字粘连
    t = re.sub(r'</?(?:table|tr|td|th|tbody|thead|ruby|rt|rp|img|a|div|span|br|p|b|i|font)\b[^>]*>', ' ', text, flags=re.IGNORECASE)
    # HTML 注释 <!-- image-->
    t = re.sub(r'<!--.*?-->', ' ', t)
    # Obsidian 内部注释 %%...%%
    t = re.sub(r'%%.*?%%', ' ', t)
    return t

def normalize_digits(text: str) -> str:
    """将上下标数字归一化，并合并带空格的小数和公式内带空格的整数"""
    def fix_math_digits(m):
        inner = m.group(1)
        inner = re.sub(r'\\(?:mathrm|mathbf|mathsf|bf)\b', '', inner)
        inner = re.sub(r'\^\s*\{?\s*([0-9+-]+)\s*\}?', lambda sm: sm.group(1).translate(SUP_DIGITS_MAP), inner)
        inner = re.sub(r'_\s*\{?\s*([0-9+-]+)\s*\}?', lambda sm: sm.group(1).translate(SUB_DIGITS_MAP), inner)
        inner = inner.replace('{', '').replace('}', '')
        inner = re.sub(r'\s+([₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻])', r'\1', inner)
        inner = re.sub(r'(\d)\s*\.\s*(\d)', r'\1.\2', inner)
        while re.search(r'(\d)\s+(\d)', inner):
            inner = re.sub(r'(\d)\s+(\d)', r'\1\2', inner)
        return f"${inner}$"

    text = re.sub(r'\$([^$]+)\$', fix_math_digits, text)
    text = re.sub(r'<sup\b[^>]*>\s*([0-9+-]+)\s*</sup>', lambda sm: sm.group(1).translate(SUP_DIGITS_MAP), text, flags=re.IGNORECASE)
    text = re.sub(r'<sub\b[^>]*>\s*([0-9+-]+)\s*</sub>', lambda sm: sm.group(1).translate(SUB_DIGITS_MAP), text, flags=re.IGNORECASE)
    text = text.translate(SUB_MAP).translate(SUP_MAP)
    # 归一化 LaTeX 外部因 OCR 导致的带空格浮点数，如 "3 . 5" -> "3.5"
    text = re.sub(r'(\d)\s*\.\s*(\d)', r'\1.\2', text)
    return text

def extract_numbers(text: str) -> list[str]:
    """提取内容文本中的数字序列（已脱敏标签和属性）"""
    clean = strip_markup(text)
    norm = normalize_digits(clean)
    return re.findall(r'\d+(?:\.\d+)?', norm)

SCRIPT_SUP_DIGITS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
SCRIPT_SUB_DIGITS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")

def to_unicode_script_digits(text: str) -> str:
    """在归一化为普通数字前，将公式与HTML内的上下标数字统一转为 Unicode 上下标数字"""
    def fix_math(m):
        inner = m.group(1)
        inner = re.sub(r"\\(?:mathrm|mathbf|mathsf|bf)\b", "", inner)
        inner = re.sub(r"\^\s*\{?\s*([0-9]+)\s*\}?", lambda sm: sm.group(1).translate(SCRIPT_SUP_DIGITS), inner)
        inner = re.sub(r"_\s*\{?\s*([0-9]+)\s*\}?", lambda sm: sm.group(1).translate(SCRIPT_SUB_DIGITS), inner)
        inner = re.sub(r"_\s*([0-9])", lambda sm: sm.group(1).translate(SCRIPT_SUB_DIGITS), inner)
        inner = re.sub(r"\^\s*([0-9])", lambda sm: sm.group(1).translate(SCRIPT_SUP_DIGITS), inner)
        return inner
    t = re.sub(r"\$([^$]+)\$", fix_math, text)
    t = re.sub(r"<sup\b[^>]*>\s*([0-9]+)\s*</sup>", lambda sm: sm.group(1).translate(SCRIPT_SUP_DIGITS), t, flags=re.IGNORECASE)
    t = re.sub(r"<sub\b[^>]*>\s*([0-9]+)\s*</sub>", lambda sm: sm.group(1).translate(SCRIPT_SUB_DIGITS), t, flags=re.IGNORECASE)
    return t

def extract_script_digits(text: str) -> list[tuple[str, str, str]]:
    """按顺序提取全部上下标数字（⁰¹²³⁴⁵⁶⁷⁸⁹ 与 ₀₁₂₃₄₅₆₇₈₉），在归一化前进行纯正比对，防止指数被转为普通数字"""
    clean = strip_markup(text)
    t = to_unicode_script_digits(clean)
    matches = []
    for m in re.finditer(r"[⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉]", t):
        char = m.group(0)
        start = m.start()
        end = m.end()
        ctx = t[max(0, start-15):min(len(t), end+15)].replace("\n", " ")
        matches.append((char, char, ctx))
    return matches

def extract_arrows(text: str) -> list[tuple[str, str, str]]:
    """按顺序提取箭头（归一化为 ↑、↓、→，并记录原始写法及上下文）"""
    clean = strip_markup(text)
    pattern = re.compile(r"\\uparrow|\\downarrow|\\rightarrow|\\to|[↑↓→]|->|(?<!「)」|\{\s*\}|(?<=先↑后)\{")
    matches = []
    for m in pattern.finditer(clean):
        raw = m.group(0)
        start = m.start()
        end = m.end()
        # 排除 \dot 附属的大括号
        if re.match(r"\{\s*\}", raw) and clean[max(0, start-10):start].rstrip().endswith(r"\dot"):
            continue
        norm = None
        if raw in ("↑", r"\uparrow"):
            norm = "↑"
        elif raw in ("↓", r"\downarrow", "」", "{"):
            norm = "↓"
        elif raw in ("→", r"\rightarrow", r"\to", "->") or re.match(r"\{\s*\}", raw):
            norm = "→"
        if norm:
            ctx = clean[max(0, start-15):min(len(clean), end+15)].replace("\n", " ")
            matches.append((norm, raw, ctx))
    return matches

def extract_comparisons(text: str) -> list[tuple[str, str, str]]:
    """按顺序提取比较符号（归一化为 <、>、≤、≥，并记录原始写法及上下文）"""
    clean = strip_markup(text)
    # 去除 Markdown 引用行开头的 >
    clean = re.sub(r"(?m)^\s*>", " ", clean)
    pattern = re.compile(r"\\leq|\\geq|\\le|\\ge|&le;|&ge;|&lt;|&gt;|[≤≥<>＜＞]")
    matches = []
    for m in pattern.finditer(clean):
        raw = m.group(0)
        start = m.start()
        end = m.end()
        norm = None
        if raw in ("≤", r"\leq", r"\le", "&le;"):
            norm = "≤"
        elif raw in ("≥", r"\geq", r"\ge", "&ge;"):
            norm = "≥"
        elif raw in ("<", "&lt;", "＜"):
            norm = "<"
        elif raw in (">", "&gt;", "＞"):
            norm = ">"
        if norm:
            ctx = clean[max(0, start-15):min(len(clean), end+15)].replace("\n", " ")
            matches.append((norm, raw, ctx))
    return matches

def get_heading_stats(text: str) -> dict:
    """统计 Markdown 标题数量（## 与 ###，区分有效标题与空标题）"""
    # 仅排除整行就是纯水印的标题行（^#{2,3}\s*Q?\s*天天师[兄兑]\s*$），标题含其他文字时照常计数
    clean_text = re.sub(r"(?m)^#{2,3}\s*Q?\s*天天师[兄兑]\s*$", "", text)
    h2 = re.findall(r"(?m)^##\s+\S+", clean_text)
    h3 = re.findall(r"(?m)^###\s+\S+", clean_text)
    empty_h2 = re.findall(r"(?m)^##\s*$", clean_text)
    empty_h3 = re.findall(r"(?m)^###\s*$", clean_text)
    return {
        "h2_count": len(h2),
        "h3_count": len(h3),
        "empty_h2_count": len(empty_h2),
        "empty_h3_count": len(empty_h3),
    }

def extract_chinese(text: str) -> str:
    """提取纯中文字符串"""
    clean = strip_markup(text)
    return ''.join(re.findall(r'[\u4e00-\u9fff]', clean))

def get_stats(text: str) -> dict:
    highlights = re.findall(r'==[^=\n]+==', text)
    wikilinks = re.findall(r'\[\[[^\]\n]+\]\]', text)
    questions = re.findall(r'\*\*\d{4}N[0-9\-]+\*\*', text)
    md_imgs = re.findall(r'!\[.*?\]\(.*?\)', text)
    html_imgs = re.findall(r'<img\s+[^>]*src=["\x27]([^"\x27]+)["\x27]', text)
    
    return {
        "highlights_count": len(highlights),
        "highlights": highlights,
        "wikilinks_count": len(wikilinks),
        "wikilinks": wikilinks,
        "questions_count": len(questions),
        "questions": questions,
        "images_count": len(md_imgs) + len(html_imgs),
        "images": md_imgs + [f'<img src="{src}"/>' for src in html_imgs],
    }

def verify_file(orig_path: Path, new_path: Path) -> dict:
    orig_text = orig_path.read_text(encoding='utf-8')
    new_text = new_path.read_text(encoding='utf-8')

    results = {
        "file": orig_path.name,
        "passed": True,
        "failures": [],
        "warnings": [],
        "number_check": {},
        "chinese_diff": {},
        "stats_comparison": {},
    }

    # 1. 数字比对（顺序和值必须完全一致）
    orig_nums = extract_numbers(orig_text)
    new_nums = extract_numbers(new_text)

    num_match = (orig_nums == new_nums)
    results["number_check"] = {
        "orig_count": len(orig_nums),
        "new_count": len(new_nums),
        "match": num_match,
    }

    if not num_match:
        results["passed"] = False
        diff_info = []
        max_len = max(len(orig_nums), len(new_nums))
        for idx in range(max_len):
            o = orig_nums[idx] if idx < len(orig_nums) else "<缺失>"
            n = new_nums[idx] if idx < len(new_nums) else "<缺失>"
            if o != n:
                context_o = orig_nums[max(0, idx-2):min(len(orig_nums), idx+3)]
                context_n = new_nums[max(0, idx-2):min(len(new_nums), idx+3)]
                diff_info.append(f"位置 {idx}: 原文 '{o}' vs 新文 '{n}'\n    原文上下文: {context_o}\n    新文上下文: {context_n}")
                if len(diff_info) >= 5:
                    break
        results["failures"].append("【数字比对失败】出现顺序或数值不一致:\n  " + "\n  ".join(diff_info))

    # 2. 上下标数字比对（归一化为普通数字前，纯上下标数字顺序必须完全一致，防止指数被误降解为普通数字）
    orig_scripts = extract_script_digits(orig_text)
    new_scripts = extract_script_digits(new_text)
    script_match = ([x[0] for x in orig_scripts] == [x[0] for x in new_scripts])

    if not script_match:
        results["passed"] = False
        diff_info = []
        max_len = max(len(orig_scripts), len(new_scripts))
        for idx in range(max_len):
            o = orig_scripts[idx][0] if idx < len(orig_scripts) else "<缺失>"
            n = new_scripts[idx][0] if idx < len(new_scripts) else "<缺失>"
            if o != n:
                ctx_o = orig_scripts[idx][2] if idx < len(orig_scripts) else ""
                diff_info.append(f"位置 {idx}: 原文 '{o}' vs 新文 '{n}' (上下文: {ctx_o})")
                if len(diff_info) >= 5:
                    break
        results["failures"].append("【上下标数字比对失败】出现顺序或字符不一致（防止指数被误降解为普通数字）:\n  " + "\n  ".join(diff_info))

    results["script_digits_check"] = {
        "orig_count": len(orig_scripts),
        "new_count": len(new_scripts),
        "match": script_match,
    }

    # 3. 箭头比对（顺序和归一化符号必须完全一致）
    orig_arrows = extract_arrows(orig_text)
    new_arrows = extract_arrows(new_text)
    arr_match = ([x[0] for x in orig_arrows] == [x[0] for x in new_arrows])
    
    arrow_changes = []
    if arr_match:
        for idx in range(len(orig_arrows)):
            o_norm, o_raw, o_ctx = orig_arrows[idx]
            n_norm, n_raw, n_ctx = new_arrows[idx]
            if o_raw != n_raw:
                arrow_changes.append({
                    "idx": idx,
                    "norm": o_norm,
                    "orig_raw": o_raw,
                    "new_raw": n_raw,
                    "context": o_ctx
                })
    else:
        results["passed"] = False
        diff_info = []
        max_len = max(len(orig_arrows), len(new_arrows))
        for idx in range(max_len):
            o = orig_arrows[idx][0] if idx < len(orig_arrows) else "<缺失>"
            n = new_arrows[idx][0] if idx < len(new_arrows) else "<缺失>"
            if o != n:
                ctx_o = orig_arrows[idx][2] if idx < len(orig_arrows) else ""
                diff_info.append(f"位置 {idx}: 原文 '{o}' vs 新文 '{n}' (上下文: {ctx_o})")
                if len(diff_info) >= 5:
                    break
        results["failures"].append("【箭头比对失败】出现顺序或符号不一致:\n  " + "\n  ".join(diff_info))

    results["arrow_check"] = {
        "orig_count": len(orig_arrows),
        "new_count": len(new_arrows),
        "match": arr_match,
        "changes": arrow_changes,
    }

    # 3. 比较符号比对（顺序和归一化符号必须完全一致）
    orig_comps = extract_comparisons(orig_text)
    new_comps = extract_comparisons(new_text)
    comp_match = ([x[0] for x in orig_comps] == [x[0] for x in new_comps])

    comp_changes = []
    if comp_match:
        for idx in range(len(orig_comps)):
            o_norm, o_raw, o_ctx = orig_comps[idx]
            n_norm, n_raw, n_ctx = new_comps[idx]
            if o_raw != n_raw:
                comp_changes.append({
                    "idx": idx,
                    "norm": o_norm,
                    "orig_raw": o_raw,
                    "new_raw": n_raw,
                    "context": o_ctx
                })
    else:
        results["passed"] = False
        diff_info = []
        max_len = max(len(orig_comps), len(new_comps))
        for idx in range(max_len):
            o = orig_comps[idx][0] if idx < len(orig_comps) else "<缺失>"
            n = new_comps[idx][0] if idx < len(new_comps) else "<缺失>"
            if o != n:
                ctx_o = orig_comps[idx][2] if idx < len(orig_comps) else ""
                diff_info.append(f"位置 {idx}: 原文 '{o}' vs 新文 '{n}' (上下文: {ctx_o})")
                if len(diff_info) >= 5:
                    break
        results["failures"].append("【比较符号比对失败】出现顺序或符号不一致:\n  " + "\n  ".join(diff_info))

    results["comp_check"] = {
        "orig_count": len(orig_comps),
        "new_count": len(new_comps),
        "match": comp_match,
        "changes": comp_changes,
    }

    # 4. 标题数量统计比对（## 与 ### 必须严格一致，不得新增标题）
    orig_hd = get_heading_stats(orig_text)
    new_hd = get_heading_stats(new_text)
    hd_match = (orig_hd["h2_count"] == new_hd["h2_count"] and orig_hd["h3_count"] == new_hd["h3_count"])
    if not hd_match:
        results["passed"] = False
        results["failures"].append(
            f"【标题数量不一致】原 H2: {orig_hd['h2_count']}, 新 H2: {new_hd['h2_count']}; "
            f"原 H3: {orig_hd['h3_count']}, 新 H3: {new_hd['h3_count']}"
        )
    results["heading_check"] = {
        "orig": orig_hd,
        "new": new_hd,
        "match": hd_match,
    }

    # 2. 中文字符比对
    orig_ch = extract_chinese(orig_text)
    new_ch = extract_chinese(new_text)

    sm = difflib.SequenceMatcher(None, orig_ch, new_ch)
    deleted_blocks = []
    added_blocks = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ('delete', 'replace'):
            deleted_blocks.append(orig_ch[i1:i2])
        if tag in ('insert', 'replace'):
            added_blocks.append(new_ch[j1:j2])

    c_orig = Counter(orig_ch)
    c_new = Counter(new_ch)
    del_counter = c_orig - c_new
    add_counter = c_new - c_orig

    results["chinese_diff"] = {
        "orig_count": len(orig_ch),
        "new_count": len(new_ch),
        "deleted_blocks": deleted_blocks,
        "added_blocks": added_blocks,
        "deleted_counts": dict(del_counter),
        "added_counts": dict(add_counter),
    }

    # 3. 统计标记比对
    orig_stats = get_stats(orig_text)
    new_stats = get_stats(new_text)

    results["stats_comparison"] = {
        "highlights": {"orig": orig_stats["highlights_count"], "new": new_stats["highlights_count"]},
        "wikilinks": {"orig": orig_stats["wikilinks_count"], "new": new_stats["wikilinks_count"]},
        "questions": {"orig": orig_stats["questions_count"], "new": new_stats["questions_count"]},
        "images": {"orig": orig_stats["images_count"], "new": new_stats["images_count"]},
        "orig_images": orig_stats["images"],
        "new_images": new_stats["images"],
    }

    if orig_stats["highlights_count"] != new_stats["highlights_count"]:
        results["passed"] = False
        results["failures"].append(f"【高亮标记数量不一致】原: {orig_stats['highlights_count']}, 新: {new_stats['highlights_count']}")

    if orig_stats["wikilinks_count"] != new_stats["wikilinks_count"]:
        results["passed"] = False
        results["failures"].append(f"【双链数量不一致】原: {orig_stats['wikilinks_count']}, 新: {new_stats['wikilinks_count']}")

    if orig_stats["questions_count"] != new_stats["questions_count"]:
        results["passed"] = False
        results["failures"].append(f"【真题条目数量不一致】原: {orig_stats['questions_count']}, 新: {new_stats['questions_count']}")

    if new_stats["images_count"] < orig_stats["images_count"]:
        diff_imgs = set(orig_stats["images"]) - set(new_stats["images"])
        results["warnings"].append(f"图片引用减少 {len(diff_imgs)} 处: {list(diff_imgs)}")

    return results

def format_report_md(res: dict) -> str:
    lines = []
    lines.append(f"### 文件：`{res['file']}` 验证结果：{'✅ 通过 (PASS)' if res['passed'] else '❌ 失败 (FAIL)'}")
    lines.append("")
    
    # 1. 数字
    nc = res['number_check']
    lines.append(f"1. **数字比对**：{'完全一致 (PASS)' if nc['match'] else '不一致 (FAIL)'}")
    lines.append(f"   - 原文件数字数：{nc['orig_count']}，修改后数字数：{nc['new_count']}")

    # 2. 上下标数字比对
    sdc = res.get('script_digits_check', {})
    lines.append(f"2. **上下标数字比对**：{'完全一致 (PASS)' if sdc.get('match') else '不一致 (FAIL)'}")
    lines.append(f"   - 原文件上下标数：{sdc.get('orig_count', 0)}，修改后上下标数：{sdc.get('new_count', 0)}")

    # 3. 箭头比对
    ac = res.get('arrow_check', {})
    lines.append(f"3. **箭头比对**：{'完全一致 (PASS)' if ac.get('match') else '不一致 (FAIL)'}")
    lines.append(f"   - 原文件箭头数：{ac.get('orig_count', 0)}，修改后箭头数：{ac.get('new_count', 0)}")
    if ac.get('changes'):
        lines.append(f"   - 格式归一化处数：{len(ac['changes'])}")

    # 4. 比较符号比对
    cc = res.get('comp_check', {})
    lines.append(f"4. **比较符号比对**：{'完全一致 (PASS)' if cc.get('match') else '不一致 (FAIL)'}")
    lines.append(f"   - 原文件比较符数：{cc.get('orig_count', 0)}，修改后比较符数：{cc.get('new_count', 0)}")
    if cc.get('changes'):
        lines.append(f"   - 格式归一化处数：{len(cc['changes'])}")

    # 5. 标题数量统计
    hc = res.get('heading_check', {})
    lines.append(f"5. **标题数量比对**：{'完全一致 (PASS)' if hc.get('match') else '不一致 (FAIL)'}")
    lines.append(f"   - ## 标题：原 {hc['orig']['h2_count']} vs 新 {hc['new']['h2_count']} | ### 标题：原 {hc['orig']['h3_count']} vs 新 {hc['new']['h3_count']}")
    
    # 6. 中文字符
    cd = res['chinese_diff']
    lines.append(f"6. **中文字符比对**：")
    lines.append(f"   - 原字符数：{cd['orig_count']}，修改后字符数：{cd['new_count']}（净差：{cd['new_count'] - cd['orig_count']}）")
    if cd['deleted_blocks']:
        lines.append(f"   - 被删除/变动的文字块：`{'`、`'.join(cd['deleted_blocks'][:10])}`")
    if cd['added_blocks']:
        lines.append(f"   - 新增/变动的文字块：`{'`、`'.join(cd['added_blocks'][:10])}`")
    
    # 7. 标记统计
    sc = res['stats_comparison']
    lines.append(f"7. **关键标记数量统计**：")
    lines.append(f"   | 统计项 | 修改前 | 修改后 | 判定 |")
    lines.append(f"   | :--- | :---: | :---: | :---: |")
    lines.append(f"   | `==高亮==` | {sc['highlights']['orig']} | {sc['highlights']['new']} | {'✅ 一致' if sc['highlights']['orig']==sc['highlights']['new'] else '❌ 差异'} |")
    lines.append(f"   | `[[双链]]` | {sc['wikilinks']['orig']} | {sc['wikilinks']['new']} | {'✅ 一致' if sc['wikilinks']['orig']==sc['wikilinks']['new'] else '❌ 差异'} |")
    lines.append(f"   | 真题条目 `**YYYYN...**` | {sc['questions']['orig']} | {sc['questions']['new']} | {'✅ 一致' if sc['questions']['orig']==sc['questions']['new'] else '❌ 差异'} |")
    lines.append(f"   | 图片引用 | {sc['images']['orig']} | {sc['images']['new']} | {'✅ 一致' if sc['images']['orig']==sc['images']['new'] else 'ℹ️ 见详情'} |")

    if res['warnings']:
        lines.append("")
        lines.append(f"**提示与说明**：")
        for w in res['warnings']:
            lines.append(f"- {w}")

    if res['failures']:
        lines.append("")
        lines.append(f"**失败原因**：")
        for f in res['failures']:
            lines.append(f"- {f}")

    lines.append("")
    return "\n".join(lines)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: verify_notes.py <orig_file> <new_file>")
        sys.exit(1)
    res = verify_file(Path(sys.argv[1]), Path(sys.argv[2]))
    if "--json" in sys.argv:
        import json
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(format_report_md(res))
