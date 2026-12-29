#!/usr/bin/env python3
"""Fix: proper subject-aware matching, handle all edge cases."""

import os
import re
import shutil

VAULT = "/Users/guozhexuan/Documents/天天师兄笔记"
PDF_TARGET = os.path.join(VAULT, "原始讲义")

PDF_DIRS = {
    "内科学": ["/Users/guozhexuan/Documents/2026.5.8 天天师兄27考研讲义 内科含诊断+部分外科和病理 第一批"],
    "生理学": [
        "/Users/guozhexuan/Documents/天天师兄 27 考研讲义 生理 第一批",
        "/Users/guozhexuan/Documents/天天师兄27考研讲义 生理 第二批",
        "/Users/guozhexuan/Documents/天天师兄27考研讲义 生理 最后一批",
    ],
    "病理学": [
        "/Users/guozhexuan/Documents/天天师兄27考研讲义 病理 第一批",
        "/Users/guozhexuan/Documents/天天师兄27考研讲义 病理 最后一批",
    ],
}

NOTE_DIRS = {
    "生理学": os.path.join(VAULT, "生理学"),
    "病理学": os.path.join(VAULT, "病理学"),
    "内科学": os.path.join(VAULT, "内科学"),
}


def clear_all_links():
    """Remove all [[原始讲义/...]] lines from all notes."""
    for subj, dirpath in NOTE_DIRS.items():
        for fname in sorted(os.listdir(dirpath)):
            if not fname.endswith('.md'):
                continue
            path = os.path.join(dirpath, fname)
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            new_content = re.sub(r'\n\n?\[\[原始讲义/[^\]]+\]\]\n?', '\n', content)
            if new_content != content:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(new_content)


def extract_topic_from_pdf(fname):
    """Extract topic from PDF filename like '01 27考研：内科 COPD ...pdf'"""
    # Remove leading number
    t = re.sub(r'^\d+\s*', '', fname)
    # Remove suffix
    t = re.sub(r'\s*核心.*$', '', t)
    # Remove "27考研：科目 " prefix
    t = re.sub(r'^27考研：\S+\s*', '', t)
    t = t.strip()
    return t


def extract_topic_from_note(fname):
    """Extract topic from note filename like '01_COPD.md'"""
    t = fname.replace('.md', '')
    t = re.sub(r'^\d+_', '', t)
    return t


def normalize(t):
    """Normalize topic string for fuzzy comparison."""
    # Remove parenthetical content
    t = re.sub(r'[（(][^)）]*[)）]', '', t)
    # Remove special chars, spaces
    t = t.replace('&', '').replace('和', '').replace(' ', '')
    return t


def match_pdf(note_topic, note_subject, pdfs):
    """Find best matching PDF for a note within the same subject."""
    note_norm = normalize(note_topic)
    candidates = [p for p in pdfs if p["subject"] == note_subject]

    # Try exact normalized match first
    for p in candidates:
        if normalize(p["clean_name"]) == note_norm:
            return p

    # Fuzzy: check if one contains the other
    best = None
    best_len = 0
    for p in candidates:
        pn = normalize(p["clean_name"])
        if len(note_norm) >= 3 and len(pn) >= 3:
            if note_norm in pn or pn in note_norm:
                if len(pn) > best_len:
                    best_len = len(pn)
                    best = p

    return best


def main():
    # Step 1: Clear old state
    print("=== Clearing old links ===")
    clear_all_links()
    if os.path.exists(PDF_TARGET):
        shutil.rmtree(PDF_TARGET)
        print("Removed old PDF directory")

    # Step 2: Collect and copy PDFs
    print("\n=== Collecting PDFs ===")
    all_pdfs = []
    for subj, dirs in PDF_DIRS.items():
        for d in dirs:
            if not os.path.isdir(d):
                continue
            for fname in sorted(os.listdir(d)):
                if not fname.endswith('.pdf'):
                    continue
                topic = extract_topic_from_pdf(fname)
                # Clean filename for storage: replace & with 和, remove special chars
                clean_name = topic.replace(' & ', '和').replace('&', '和')
                clean_name = re.sub(r'[\\/:*?"<>|]', '-', clean_name)
                clean_name = clean_name.strip()
                if not clean_name:
                    continue
                all_pdfs.append({
                    "src": os.path.join(d, fname),
                    "subject": subj,
                    "clean_name": clean_name,
                })

    print(f"Found {len(all_pdfs)} PDFs")

    print("\n=== Copying PDFs into vault ===")
    pdf_by_subj_and_topic = {}  # (subject, topic) -> rel_path
    for p in all_pdfs:
        subj_dir = os.path.join(PDF_TARGET, p["subject"])
        os.makedirs(subj_dir, exist_ok=True)
        dst = os.path.join(subj_dir, p["clean_name"] + ".pdf")
        if not os.path.exists(dst):
            shutil.copy2(p["src"], dst)
        rel = os.path.join("原始讲义", p["subject"], p["clean_name"] + ".pdf")

    print(f"Copied to {PDF_TARGET}")

    # Step 3: Match and link
    print("\n=== Matching and linking ===")
    total = 0
    unmatched = []

    for subj, dirpath in NOTE_DIRS.items():
        for fname in sorted(os.listdir(dirpath)):
            if not fname.endswith('.md'):
                continue

            note_path = os.path.join(dirpath, fname)
            note_topic = extract_topic_from_note(fname)

            pdf = match_pdf(note_topic, subj, all_pdfs)
            if pdf is None:
                unmatched.append(f"{subj}/{fname} ({note_topic})")
                continue

            subj_dir = os.path.join(PDF_TARGET, pdf["subject"])
            clean_fname = pdf["clean_name"] + ".pdf"
            dst = os.path.join(subj_dir, clean_fname)

            # Ensure PDF is copied (in case it wasn't before)
            if not os.path.exists(dst):
                os.makedirs(subj_dir, exist_ok=True)
                shutil.copy2(pdf["src"], dst)

            rel_path = os.path.join("原始讲义", pdf["subject"], clean_fname)
            wiki_link = f"[[{rel_path}|📄 原始讲义]]"

            with open(note_path, 'r', encoding='utf-8') as f:
                content = f.read()

            parts = content.split('---', 2)
            if len(parts) >= 3:
                new_content = parts[0] + '---' + parts[1] + '---\n\n' + wiki_link + '\n\n' + parts[2].lstrip()
            else:
                new_content = wiki_link + '\n\n' + content

            with open(note_path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            total += 1

    print(f"\n=== Done: {total} linked, {len(unmatched)} unmatched ===")
    for u in unmatched:
        print(f"  UNMATCHED: {u}")


if __name__ == "__main__":
    main()
