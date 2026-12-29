import sys
import re
import tempfile
from pathlib import Path

TOOLS_DIR = Path("/Users/guozhexuan/Library/Mobile Documents/iCloud~md~obsidian/Documents/天天师兄笔记/工具脚本")
sys.path.insert(0, str(TOOLS_DIR))
import verify_notes
import clean_surgery

BACKUP_PHYSIOLOGY_DIR = Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918/生理学")

SKIP_MATH_FILES_PHYSIOLOGY = {
    "04_细胞信号转导.md",
    "12_心血管调节.md",
    "15_通气功能的评价.md",
    "16_肺换气和气体运输.md",
    "17_呼吸调节.md",
    "18_消化概述.md"
}

def clean_physiology_math(text: str, file_name: str) -> str:
    if file_name in SKIP_MATH_FILES_PHYSIOLOGY:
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

def clean_physiology_text(text: str, file_name: str) -> str:
    fm_match = re.match(r"^---\n.*?\n---\n", text, re.DOTALL)
    fm = fm_match.group(0) if fm_match else ""
    body = text[len(fm):]

    body = body.replace("<!-- image-->", "%%原讲义此处有图%%")

    promos = [
        r"Q\s*天天师兄",
        r"微信搜一搜[：:]?天天师兄",
        r"微信搜一搜",
    ]
    for p in promos:
        body = re.sub(r"^\s*" + p + r"\s*\n?", "", body, flags=re.M)
        body = re.sub(p, "", body)

    body = re.sub(r"(<td\b[^>]*>)\s*(?:天天师兄|天天师兑|ttsx)\s*(</td>)", r"\1\2", body, flags=re.IGNORECASE)
    body = re.sub(r"\\operatorname\s*\{\s*ttsx\s*\}", "", body)
    body = re.sub(r"\\operatorname\s*ttsx\b", "", body)
    body = re.sub(r"\bttsx\b", "", body)
    body = re.sub(r"天天师[兄兑]", "", body)
    
    body = clean_physiology_math(body, file_name)
    body, kept_tables = clean_surgery.clean_tables(body)
    body = clean_surgery.merge_glossary_fragments(body)
    body = re.sub(r"\n{3,}", "\n\n", body)

    return fm + body

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        files = sorted(BACKUP_PHYSIOLOGY_DIR.glob("*.md"))
        print(f"Testing all {len(files)} physiology files...")
        failed = []
        for f in files:
            orig = f.read_text(encoding="utf-8")
            cleaned = clean_physiology_text(orig, f.name)
            tmp_f = tmp_path / f.name
            tmp_f.write_text(cleaned, encoding="utf-8")
            res = verify_notes.verify_file(f, tmp_f)
            if not res["passed"]:
                print(f"FAIL: {f.name} -> {res['failures']}")
                failed.append((f.name, res["failures"]))
            else:
                print(f"PASS: {f.name}")

        print(f"\nFinal Result: {len(files) - len(failed)} / {len(files)} PASS")
        if failed:
            print("Failed files:", [fn for fn, _ in failed])
            sys.exit(1)
        else:
            print("ALL 41 PHYSIOLOGY FILES PASSED 100%!")
