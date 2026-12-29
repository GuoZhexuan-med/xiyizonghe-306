#!/usr/bin/env python3
"""Convert HTML tables containing LaTeX formulas to Markdown tables.

Obsidian does not render $...$ math inside HTML tags.
This script finds <table> elements that contain math formulas
and converts them to Markdown table format.
"""

import os
import re

VAULT = "/Users/guozhexuan/Documents/天天师兄笔记"
NOTE_DIRS = ["生理学", "病理学", "内科学"]


def parse_html_table(table_html):
    """Parse an HTML <table> into a list of rows, each row a list of cells."""
    # Extract rows
    rows = []
    for tr_match in re.finditer(r'<tr>(.*?)</tr>', table_html, re.DOTALL):
        cells = []
        for td_match in re.finditer(r'<td([^>]*)>(.*?)</td>', tr_match.group(1), re.DOTALL):
            attrs = td_match.group(1)
            content = td_match.group(2).strip()
            # Parse rowspan/colspan
            rowspan = 1
            colspan = 1
            m = re.search(r'rowspan\s*=\s*(\d+)', attrs)
            if m:
                rowspan = int(m.group(1))
            m = re.search(r'colspan\s*=\s*(\d+)', attrs)
            if m:
                colspan = int(m.group(1))
            cells.append({'content': content, 'rowspan': rowspan, 'colspan': colspan})
        if cells:
            rows.append(cells)
    return rows


def rows_to_markdown(rows):
    """Convert parsed rows to a Markdown table string."""
    if not rows:
        return ""

    # Determine max columns
    max_cols = max(
        sum(cell['colspan'] for cell in row)
        for row in rows
    )

    # Expand cells with colspan by duplicating content
    expanded_rows = []
    for row in rows:
        expanded = []
        for cell in row:
            expanded.append(cell['content'])
            for _ in range(cell['colspan'] - 1):
                expanded.append('')  # empty for spanned columns
        # Pad short rows
        while len(expanded) < max_cols:
            expanded.append('')
        expanded_rows.append(expanded[:max_cols])

    # If first row looks like a header (all cells short), make it the header
    header_idx = 0
    first_row_lens = [len(c) for c in expanded_rows[0]]
    if max(first_row_lens) < 80 and all(l < 80 for l in first_row_lens):
        header_idx = 0
    else:
        header_idx = -1  # no header row

    lines = []
    for i, row in enumerate(expanded_rows):
        # Escape pipe characters in cells (they break table syntax)
        escaped = [c.replace('|', '\\|') for c in row]
        lines.append('| ' + ' | '.join(escaped) + ' |')
        if i == header_idx:
            # Add separator row
            lines.append('| ' + ' | '.join(['---'] * len(row)) + ' |')

    # If no header was detected, add separator after first row anyway
    if header_idx == -1:
        lines.insert(1, '| ' + ' | '.join(['---'] * max_cols) + ' |')

    return '\n'.join(lines)


def has_math_formula(table_html):
    """Check if a table contains $...$ math formulas."""
    return bool(re.search(r'\$[^$]+\$', table_html))


def convert_file(filepath):
    """Convert all HTML tables with formulas to Markdown in the given file."""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    original = content

    def replace_table(m):
        table_html = m.group(0)
        if not has_math_formula(table_html):
            return table_html  # keep as-is

        rows = parse_html_table(table_html)
        if len(rows) < 2:
            return table_html  # too small to convert

        md_table = rows_to_markdown(rows)
        return '\n' + md_table + '\n'

    # Match HTML tables (non-greedy between <table> and </table>)
    content = re.sub(r'<table>.*?</table>', replace_table, content, flags=re.DOTALL)

    if content != original:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        # Count how many tables were converted
        old_count = len(re.findall(r'<table>.*?</table>', original, re.DOTALL))
        new_count = len(re.findall(r'<table>.*?</table>', content, re.DOTALL))
        return old_count - new_count
    return 0


def main():
    total_converted = 0
    files_changed = 0

    for subj in NOTE_DIRS:
        dirpath = os.path.join(VAULT, subj)
        if not os.path.isdir(dirpath):
            continue
        for fname in sorted(os.listdir(dirpath)):
            if not fname.endswith('.md'):
                continue
            path = os.path.join(dirpath, fname)
            n = convert_file(path)
            if n > 0:
                files_changed += 1
                total_converted += n
                print(f"  {subj}/{fname}: {n} 个表格")

    print(f"\n转换完成: {files_changed} 个文件, {total_converted} 个表格")


if __name__ == "__main__":
    main()
