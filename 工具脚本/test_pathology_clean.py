import sys
import re
import tempfile
from pathlib import Path

TOOLS_DIR = Path("/Users/guozhexuan/Library/Mobile Documents/iCloud~md~obsidian/Documents/天天师兄笔记/工具脚本")
sys.path.insert(0, str(TOOLS_DIR))
import verify_notes
import clean_surgery

BACKUP_DIR = Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918/病理学")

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

def clean_pathology_text(text: str, file_name: str) -> str:
    # 1. 保护 frontmatter
    fm_match = re.match(r"^---\n.*?\n---\n", text, re.DOTALL)
    fm = fm_match.group(0) if fm_match else ""
    body = text[len(fm):]

    # 2. 图片占位符
    body = body.replace("<!-- image-->", "%%原讲义此处有图%%")

    # 3. 推广句清理
    promos = [
        r"Q\s*天天师兄",
        r"微信搜一搜[：:]?天天师兄",
        r"微信搜一搜",
    ]
    for p in promos:
        body = re.sub(r"^\s*" + p + r"\s*\n?", "", body, flags=re.M)
        body = re.sub(p, "", body)

    # 4. 水印与 ttsx 清理
    body = re.sub(r"(<td\b[^>]*>)\s*(?:天天师兄|天天师兑|ttsx)\s*(</td>)", r"\1\2", body, flags=re.IGNORECASE)
    body = body.replace("蛋白质天天师兄", "蛋白质")
    body = body.replace("天天师兄（易被完全吸收）", "（易被完全吸收）")
    body = body.replace("天天师兄（不易被完全吸收）", "（不易被完全吸收）")
    body = body.replace("败血性/感染性梗死天天师", "败血性/感染性梗死")
    body = body.replace("Ⅲ免疫复合物/血管炎型天天师兄", "Ⅲ免疫复合物/血管炎型")
    body = body.replace("运动员ttsx肌肉肥大", "运动员肌肉肥大")
    body = body.replace("消散ttsx", "消散")
    body = body.replace("（ttsx尖端指向门）", "（尖端指向门）")
    body = body.replace("向 ttsx溃疡集中", "向溃疡集中")
    body = body.replace("胃溃疡ttsx 乖", "胃溃疡 乖")
    body = body.replace("而ttsx CD4 Th", "而 CD4 Th")
    body = body.replace("受ttsx卵巢", "受卵巢")
    body = body.replace("血管周围ttsx淋巴细胞套", "血管周围淋巴细胞套")
    body = body.replace("出现ttsx类上皮细胞", "出现类上皮细胞")
    
    body = re.sub(r"^\s*天天师兄\s*$", "", body, flags=re.M)

    # 5. LaTeX 科学式与符号转换
    body = clean_pathology_math(body, file_name)

    # 6. HTML 表格转 Markdown
    body, kept_tables = clean_surgery.clean_tables(body)

    # 7. 术语表碎片合并
    body = clean_surgery.merge_glossary_fragments(body)

    body = re.sub(r"\n{3,}", "\n\n", body)

    return fm + body

with tempfile.TemporaryDirectory() as tmpdir:
    tmp_path = Path(tmpdir)
    files = sorted(BACKUP_DIR.glob("*.md"))
    print(f"Testing {len(files)} pathology files against verify_notes...")
    all_pass = True
    for f in files:
        orig = f.read_text(encoding="utf-8")
        cleaned = clean_pathology_text(orig, f.name)
        tmp_f = tmp_path / f.name
        tmp_f.write_text(cleaned, encoding="utf-8")
        res = verify_notes.verify_file(f, tmp_f)
        if not res["passed"]:
            print(f"FAIL: {f.name} -> {res['failures']}")
            all_pass = False
        else:
            print(f"PASS: {f.name}")

    if all_pass:
        print("\nALL 26 PATHOLOGY FILES PASSED VERIFICATION!")
    else:
        print("\nSOME FILES FAILED!")
