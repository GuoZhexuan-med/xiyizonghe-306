import sys, re
sys.path.insert(0, "/Users/guozhexuan/Library/Mobile Documents/iCloud~md~obsidian/Documents/天天师兄笔记/工具脚本")
import verify_notes
import clean_surgery
from pathlib import Path
import tempfile

orig = Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918/生理学/16_肺换气和气体运输.md").read_text(encoding="utf-8")
fm_match = re.match(r"^---\n.*?\n---\n", orig, re.DOTALL)
fm = fm_match.group(0) if fm_match else ""
body = orig[len(fm):]
body = body.replace("<!-- image-->", "%%原讲义此处有图%%")
promos = [r"Q\s*天天师兄", r"微信搜一搜[：:]?天天师兄", r"微信搜一搜"]
for p in promos:
    body = re.sub(r"^\s*" + p + r"\s*\n?", "", body, flags=re.M)
    body = re.sub(p, "", body)
body = re.sub(r"(<td\b[^>]*>)\s*(?:天天师兄|天天师兑|ttsx)\s*(</td>)", r"\1\2", body, flags=re.IGNORECASE)

# Clean \operatorname{ttsx} before removing ttsx
body = re.sub(r"\\operatorname\s*\{\s*ttsx\s*\}", "", body)
body = re.sub(r"\\operatorname\s*ttsx\b", "", body)
body = re.sub(r"\bttsx\b", "", body)
body = re.sub(r"天天师[兄兑]", "", body)

body, kept_tables = clean_surgery.clean_tables(body)
body = clean_surgery.merge_glossary_fragments(body)
body = re.sub(r"\n{3,}", "\n\n", body)
cleaned = fm + body

with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md") as tmp:
    tmp.write(cleaned)
    tmp.flush()
    res = verify_notes.verify_file(Path("/Users/guozhexuan/backups/天天师兄笔记_20261031_032918/生理学/16_肺换气和气体运输.md"), Path(tmp.name))
    print("16_肺换气和气体运输.md Passed:", res["passed"])
    print("Failures:", res["failures"])
