#!/usr/bin/env python3
"""
clean_pathology.py - 批量整理天天师兄《病理学》讲义格式并严格自检回滚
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
PATHOLOGY_DIR = VAULT_DIR / "病理学"
BACKUP_DIR = Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918")
BACKUP_PATHOLOGY_DIR = BACKUP_DIR / "病理学"

def clean_pathology_math(text: str, file_name: str) -> str:
    def repl(m):
        raw = m.group(1).strip()
        s = raw
        if r"\dot s \dot s" in s:
            return m.group(0)

        s = s.replace(r"\surd", "√")
        # 下标
        s = re.sub(r"_\s*\{\s*([0-9+-]+)\s*\}", lambda sm: sm.group(1).translate(clean_surgery.SUB_MAP), s)
        s = re.sub(r"_\s*([0-9+-])\b", lambda sm: sm.group(1).translate(clean_surgery.SUB_MAP), s)
        # 上标
        s = re.sub(r"\^\s*\{\s*([0-9+-]+)\s*\}", lambda sm: sm.group(1).translate(clean_surgery.SUP_MAP), s)
        s = re.sub(r"\^\s*([0-9+-])\b", lambda sm: sm.group(1).translate(clean_surgery.SUP_MAP), s)

        s = re.sub(r"\\(?:mathrm|mathbf|mathsf|bf)\s*\{([^}]*)\}", r"\1", s)
        s = re.sub(r"\\(?:mathrm|mathbf|mathsf|bf)\b", "", s)

        s = s.replace("{", "").replace("}", "").strip()
        if "\\" not in s:
            return s
        return f"${s}$"

    return re.sub(r"\$([^$]+)\$", repl, text)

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

    # 3. 推广固定句清理
    promos = [
        r"Q\s*天天师兄",
        r"微信搜一搜[：:]?天天师兄",
        r"微信搜一搜",
    ]
    for p in promos:
        if re.search(p, body):
            meta["promos_removed"] += len(re.findall(p, body))
            body = re.sub(r"^\s*" + p + r"\s*\n?", "", body, flags=re.M)
            body = re.sub(p, "", body)

    # 4. 水印与 ttsx 清理
    # 单元格内的纯水印
    m_td = re.findall(r"<td\b[^>]*>\s*(?:天天师兄|天天师兑|ttsx)\s*</td>", body, flags=re.IGNORECASE)
    meta["watermarks_removed"] += len(m_td)
    body = re.sub(r"(<td\b[^>]*>)\s*(?:天天师兄|天天师兑|ttsx)\s*(</td>)", r"\1\2", body, flags=re.IGNORECASE)

    watermark_subs = [
        ("蛋白质天天师兄", "蛋白质"),
        ("天天师兄（易被完全吸收）", "（易被完全吸收）"),
        ("天天师兄（不易被完全吸收）", "（不易被完全吸收）"),
        ("败血性/感染性梗死天天师", "败血性/感染性梗死"),
        ("Ⅲ免疫复合物/血管炎型天天师兄", "Ⅲ免疫复合物/血管炎型"),
        ("运动员ttsx肌肉肥大", "运动员肌肉肥大"),
        ("消散ttsx", "消散"),
        ("（ttsx尖端指向门）", "（尖端指向门）"),
        ("向 ttsx溃疡集中", "向溃疡集中"),
        ("胃溃疡ttsx 乖", "胃溃疡 乖"),
        ("而ttsx CD4 Th", "而 CD4 Th"),
        ("受ttsx卵巢", "受卵巢"),
        ("血管周围ttsx淋巴细胞套", "血管周围淋巴细胞套"),
        ("出现ttsx类上皮细胞", "出现类上皮细胞"),
    ]
    for o_w, n_w in watermark_subs:
        if o_w in body:
            cnt = body.count(o_w)
            meta["watermarks_removed"] += cnt
            body = body.replace(o_w, n_w)

    m_alone = re.findall(r"^\s*天天师兄\s*$", body, flags=re.M)
    meta["watermarks_removed"] += len(m_alone)
    body = re.sub(r"^\s*天天师兄\s*$", "", body, flags=re.M)

    # 5. LaTeX 科学式与符号转换
    body = clean_pathology_math(body, file_name)

    # 6. HTML 表格转 Markdown
    orig_tbl_cnt = len(re.findall(r"<table", body, re.IGNORECASE))
    body, kept_tables = clean_surgery.clean_tables(body)
    new_tbl_cnt = len(re.findall(r"<table", body, re.IGNORECASE))
    meta["converted_tables"] = orig_tbl_cnt - new_tbl_cnt
    meta["kept_tables"] = kept_tables

    # 7. 术语表碎片合并
    body = clean_surgery.merge_glossary_fragments(body)

    # 消除连续多余空行
    body = re.sub(r"\n{3,}", "\n\n", body)

    return fm + body, meta

def run_batch():
    files = sorted(PATHOLOGY_DIR.glob("*.md"))
    print(f"=== 开始批量整理《病理学》讲义共 {len(files)} 篇 ===")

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
        backup_file = BACKUP_PATHOLOGY_DIR / file_name
        orig_text = backup_file.read_text(encoding="utf-8")

        new_text, meta = clean_single_file(orig_text, file_name)

        # 写入库内文件
        f.write_text(new_text, encoding="utf-8")

        # 严格验证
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

    print("\n=== 整理统计 ===")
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
