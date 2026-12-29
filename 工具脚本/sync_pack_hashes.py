#!/usr/bin/env python3
"""题包哈希比对与安全同步脚本 (sync_pack_hashes.py)
标准：
1. "格式整理前后这道题是否变化"：
   - 用 locator / qid 分别在备份原讲义和新讲义中截取题目块（题干、全部选项、==答案== 标记）。
   - 去掉格式符号后比对中文字符、数字和选项字母。
   - 两边都找到且完全一致：通过 (PASS)。
   - 原讲义里本来就没有这道题（如 2016N58）：格式整理不可能影响它，判为"非讲义正文题"，通过，并在报告中单列。
   - 原讲义有、新讲义找不到或不一致：失败 (FAIL)，该讲义对应题包不写回哈希，列入报告。
   - 只有该讲义在该题包内的所有题都通过，才写回新的 source_sha256。
2. 讲义高亮与题包 answer 不一致的情况，不作为拦截条件，只作为信息列入待核清单。
"""

import sys
import json
import re
import hashlib
from pathlib import Path

VAULT = Path("/Users/guozhexuan/Library/Mobile Documents/iCloud~md~obsidian/Documents/天天师兄笔记")
BACKUP = Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918")
PACKS_DIR = VAULT / "复习工作台/题包"

from typing import Optional, Tuple, List, Dict

import verify_notes

def strip_markup(text: str) -> str:
    """去除 HTML 标签（如 ruby/rt）与注释"""
    t = re.sub(r"</?(?:ruby|rt|rp|table|tr|td|th|div|span|p|b|i|font)\b[^>]*>", "", text)
    t = re.sub(r"<!--.*?-->", "", t)
    t = re.sub(r"%%.*?%%", "", t)
    return t

def extract_question_block(text: str, q: dict) -> Optional[str]:
    """在文本中截取指定题目的完整块（题干 + 选项 + 答案）"""
    qid = q["id"]
    loc = q.get("locator", "")
    clean = strip_markup(text)

    # 题目结束边界：下一道题、新标题、分割线、导图/精讲小结或注释、正文数字编号段落
    boundary_pat = r"\n(?:\*\*(?:\d{4}N|\d{1,3}\.)|##|---|%%|思维导图|核心精讲|\d+\.\S)"

    # 1. 直接匹配 **qid**
    m = re.search(r"\*\*" + re.escape(qid) + r"\*\*", clean)
    if m:
        start = m.start()
        next_m = re.search(boundary_pat, clean[start+5:])
        end = start + 5 + next_m.start() if next_m else len(clean)
        return clean[start:end]

    # 2. 匹配共用题干子题号，如 qid="2014N106" -> **106.**
    sub_num = re.search(r"N(\d+)", qid)
    if sub_num:
        sub_str = sub_num.group(1)
        m_sub = re.search(r"\*\*" + sub_str + r"\.\*\*", clean)
        if m_sub:
            start = m_sub.start()
            next_m = re.search(boundary_pat, clean[start+5:])
            end = start + 5 + next_m.start() if next_m else len(clean)
            return clean[start:end]

    # 3. 匹配 locator 题头
    if loc and re.search(r"\*\*" + re.escape(loc) + r"\*\*", clean):
        m_loc = re.search(r"\*\*" + re.escape(loc) + r"\*\*", clean)
        start = m_loc.start()
        next_m = re.search(boundary_pat, clean[start+5:])
        end = start + 5 + next_m.start() if next_m else len(clean)
        return clean[start:end]

    return None

def normalize_block(block: str) -> dict:
    """提取题目核心要素：纯中文字符、数字序列、选项及高亮字母"""
    # 纯中文字符
    ch = ''.join(re.findall(r'[\u4e00-\u9fff]', block))
    # 归一化数字序列（统一上下标与公式间距）
    norm = verify_notes.normalize_digits(block)
    nums = re.findall(r'\d+(?:\.\d+)?', norm)
    # 选项提取与高亮答案（支持行首选项、callout 内选项、行内紧凑选项及公式点号）
    hl_letters = []
    opt_letters = []
    pattern_opt = re.compile(r"(?:^|[^A-Za-z0-9_])(==)?([A-E])(?:\.|\$(?:\\mathrm\{)?\.)")
    for m in pattern_opt.finditer(block):
        is_hl = bool(m.group(1))
        letter = m.group(2)
        opt_letters.append(letter)
        if is_hl:
            hl_letters.append(letter)

    for m in re.finditer(r"==([A-E])\.", block):
        hl_letters.append(m.group(1))

    return {
        "chinese": ch,
        "numbers": nums,
        "options": opt_letters,
        "highlights": ''.join(sorted(set(hl_letters)))
    }

def verify_single_question(orig_text: str, new_text: str, q: dict) -> Tuple[str, str, str]:
    """比对单题在整理前后是否变化
    返回: (状态 ['PASS', 'NON_BODY_PASS', 'FAIL'], 详情信息, 高亮不一致告警)
    """
    orig_block = extract_question_block(orig_text, q)
    new_block = extract_question_block(new_text, q)

    # 原讲义中本来就没有这道题
    if not orig_block:
        return 'NON_BODY_PASS', f"原讲义无此题，判为非讲义正文题", ""

    # 原讲义有，新讲义找不到
    if not new_block:
        return 'FAIL', f"原讲义存在此题，但整理后新讲义中未能定位", ""

    # 两边都找到，比对核心要素
    o_norm = normalize_block(orig_block)
    n_norm = normalize_block(new_block)

    # 0. 选项完整性校验：原讲义和新讲义的题目块都必须包含该题题包定义的全部选项，缺任何一个选项均判为失败
    expected_opts = [re.match(r'([A-E])\.', opt).group(1) for opt in q.get('options', []) if re.match(r'([A-E])\.', opt)]
    if expected_opts:
        if any(opt not in o_norm["options"] for opt in expected_opts):
            return 'FAIL', f"原讲义截取题目块缺少选项：预期 {expected_opts}，实得 {o_norm['options']}", ""
        if any(opt not in n_norm["options"] for opt in expected_opts):
            return 'FAIL', f"新讲义截取题目块缺少选项：预期 {expected_opts}，实得 {n_norm['options']}", ""

    # 1. 选项字母与高亮答案必须完全一致
    if o_norm["options"] != n_norm["options"]:
        return 'FAIL', f"选项列表不一致：原 {o_norm['options']} vs 新 {n_norm['options']}", ""
    if o_norm["highlights"] != n_norm["highlights"]:
        return 'FAIL', f"高亮标记不一致：原 {o_norm['highlights']} vs 新 {n_norm['highlights']}", ""

    # 2. 数字序列必须完全一致
    if o_norm["numbers"] != n_norm["numbers"]:
        return 'FAIL', f"题内数字不一致：原 {o_norm['numbers']} vs 新 {n_norm['numbers']}", ""

    # 3. 中文字符比对（允许因格式清理去除的多余空白字符，文字本身必须一致）
    if o_norm["chinese"] != n_norm["chinese"]:
        return 'FAIL', f"题干或选项文字发生变动", ""

    # 检查讲义高亮与题包答案差异（不拦截，仅记录）
    warn = ""
    expected_ans = q.get("answer", "").strip()
    if n_norm["highlights"] and expected_ans and n_norm["highlights"] != expected_ans:
        warn = f"讲义高亮为 `{n_norm['highlights']}`，题包记录为 `{expected_ans}`"

    return 'PASS', "整理前后完全一致", warn

def sync_packs(target_sources: Optional[List[str]] = None, dry_run: bool = False) -> Dict:
    results = {
        "checked_files": {},
        "updated_packs": [],
        "non_body_questions": [],
        "passed_questions": [],
        "failed_questions": [],
        "answer_mismatches": [],
    }

    if not PACKS_DIR.exists():
        return results

    for pack_path in sorted(PACKS_DIR.glob("*.json")):
        try:
            pack_data = json.loads(pack_path.read_text(encoding="utf-8"))
        except Exception:
            continue

        pack_modified = False
        source_groups = {}
        for idx, q in enumerate(pack_data.get("questions", [])):
            src = q.get("source", "")
            if target_sources and src not in target_sources:
                continue
            source_groups.setdefault(src, []).append((idx, q))

        for src, q_list in source_groups.items():
            orig_src_path = BACKUP / src
            new_src_path = VAULT / src

            if not orig_src_path.exists() or not new_src_path.exists():
                for idx, q in q_list:
                    results["failed_questions"].append({
                        "pack": pack_path.name,
                        "qid": q["id"],
                        "source": src,
                        "reason": f"文件不存在: orig={orig_src_path.exists()}, new={new_src_path.exists()}"
                    })
                continue

            orig_text = orig_src_path.read_text(encoding="utf-8")
            new_text = new_src_path.read_text(encoding="utf-8")

            all_passed = True
            for idx, q in q_list:
                status, msg, warn = verify_single_question(orig_text, new_text, q)
                if status == 'NON_BODY_PASS':
                    results["non_body_questions"].append({
                        "pack": pack_path.name,
                        "qid": q["id"],
                        "source": src,
                        "detail": msg
                    })
                elif status == 'PASS':
                    results["passed_questions"].append({
                        "pack": pack_path.name,
                        "qid": q["id"],
                        "source": src,
                        "detail": msg
                    })
                    if warn:
                        results["answer_mismatches"].append({
                            "pack": pack_path.name,
                            "qid": q["id"],
                            "source": src,
                            "warning": warn
                        })
                else:
                    all_passed = False
                    results["failed_questions"].append({
                        "pack": pack_path.name,
                        "qid": q["id"],
                        "source": src,
                        "reason": msg
                    })

            # 如果本讲义在当前题包里的所有题都通过（包括非讲义正文题），则更新哈希
            if all_passed:
                new_hash = hashlib.sha256(new_src_path.read_bytes()).hexdigest()
                for idx, q in q_list:
                    if q.get("source_sha256") != new_hash:
                        q["source_sha256"] = new_hash
                        pack_modified = True
                results["checked_files"][src] = {
                    "status": "PASS_AND_SYNCED",
                    "new_hash": new_hash,
                    "questions_count": len(q_list)
                }
            else:
                results["checked_files"][src] = {
                    "status": "FAILED",
                    "questions_count": len(q_list)
                }

        if pack_modified and not dry_run:
            pack_path.write_text(json.dumps(pack_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            results["updated_packs"].append(pack_path.name)

    return results

if __name__ == "__main__":
    targets = sys.argv[1:] if len(sys.argv) > 1 else None
    res = sync_packs(targets, dry_run=False)
    print(json.dumps(res, ensure_ascii=False, indent=2))
