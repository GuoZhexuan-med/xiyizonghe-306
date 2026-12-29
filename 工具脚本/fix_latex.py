#!/usr/bin/env python3
"""Comprehensive fix for LaTeX spacing issues from MinerU PDF extraction.

Handles:
  1. _ { ... } -> _{...}  (space between _ and brace)
  2. ^ { ... } -> ^{...}  (space between ^ and brace)
  3. { > }, { < }, etc. -> direct operator
  4. { } empty groups -> removed
  5. \bf, \mathbf, \mathrm spacing fixes
  6. Missing $ before LaTeX commands
  7. Decimal spacing inside math mode
"""

import os
import re

VAULT = "/Users/guozhexuan/Documents/天天师兄笔记"
NOTE_DIRS = ["生理学", "病理学", "内科学"]


def extract_balanced_brace(text, start):
    depth = 0
    i = start
    while i < len(text):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start+1:i], i+1
        i += 1
    return None, start


def fix_space_between_prefix_brace(content):
    """Fix _ { ... } -> _{...} and ^ { ... } -> ^{...}"""
    content = re.sub(r'_\s+\{', r'_{', content)
    content = re.sub(r'\^\s+\{', r'^{', content)
    return content


def fix_spurious_braced_ops(content):
    """Fix { > } -> >, { < } -> <, etc."""
    for op in ['>', '<', '=', '-', '+', '/',
               r'\geq', r'\leq', r'\gg', r'\ll',
               r'\cdot', r'\times', r'\div', r'\pm', r'\mp']:
        pattern = r'\{\s*(' + re.escape(op) + r')\s*\}'
        content = re.sub(pattern, r'\1', content)
    return content


def fix_empty_brace_groups(content):
    """Remove empty subscript/superscript constructs entirely."""
    content = re.sub(r'_\s*\{\s*\}', '', content)
    content = re.sub(r'\^\s*\{\s*\}', '', content)
    content = content.replace('{ }', '')
    content = content.replace('{}', '')
    return content


def fix_double_mathrm(content):
    """Fix \\mathrm {\\mathrm{...}} -> \\mathrm{...}"""
    while '\\mathrm{\\mathrm{' in content:
        content = content.replace('\\mathrm{\\mathrm{', '\\mathrm{')
    return content


def fix_bf_spaces(content):
    """Fix {\\bf X X} -> {\\bf XX} patterns."""
    content = re.sub(
        r'\\bf\s+\{([^}]*)\}',
        lambda m: '{\\bf ' + m.group(1).replace(' ', '') + '}',
        content
    )
    content = re.sub(
        r'\{\\bf\s+([A-Za-z])\s+([A-Za-z])\s*\}',
        r'{\\bf \1\2}',
        content
    )
    content = re.sub(
        r'\{\\bf\s+([A-Za-z])\s+([A-Za-z])\s+([A-Za-z])\s*\}',
        r'{\\bf \1\2\3}',
        content
    )
    return content


def fix_mathbf_spaces(content):
    """Fix \\mathbf { ... } space before brace."""
    content = re.sub(r'\\mathbf\s+\{', r'\\mathbf{', content)
    return content


def fix_grouped_cmd_spaces(content):
    """Fix { \\cmd ... } -> {\\cmd ...} (leading/trailing spaces)."""
    def _fix(m):
        inner = m.group(1)
        return '{' + inner.strip() + '}'
    content = re.sub(r'\{\s*(\\[a-zA-Z]+(?:\{[^}]*\})?\s*[^}]*?)\s*\}', _fix, content)
    return content


def fix_subscript_spaces_inside(content):
    """Fix _{ ... } with spaces (simple cases only, skip commands)."""
    def _fix_simple(m):
        inner = m.group(1)
        if '\\' not in inner:
            return '_{' + inner.replace(' ', '') + '}'
        return m.group(0)
    content = re.sub(r'_\{\s*([^}]+?)\s*\}', _fix_simple, content)
    return content


def fix_superscript_spaces_inside(content):
    """Fix ^{ ... } with spaces (simple cases only, skip commands)."""
    def _fix_simple(m):
        inner = m.group(1)
        if '\\' not in inner:
            return '^{' + inner.replace(' ', '') + '}'
        return m.group(0)
    content = re.sub(r'\^\{\s*([^}]+?)\s*\}', _fix_simple, content)
    return content


def fix_decimal_spaces_math(content):
    """Fix 0 . 8 4 -> 0.84 inside math mode $...$."""
    def _fix_math(m):
        formula = m.group(1)
        formula = re.sub(r'(\d)\s+\.\s+(\d)', r'\1.\2', formula)
        formula = re.sub(r'(\d\.\d)\s+(\d)', r'\1\2', formula)
        formula = re.sub(r'(\d\.\d\d)\s+(\d)', r'\1\2', formula)
        return '$' + formula + '$'
    content = re.sub(r'\$([^$]+?)\$', _fix_math, content)
    return content


def fix_math_cmd(content, cmd_name):
    """Fix \\cmd { ... } by removing spaces inside the outer braces."""
    pattern = '\\' + cmd_name + ' {'
    result = []
    i = 0
    while i < len(content):
        pos = content.find(pattern, i)
        if pos == -1:
            result.append(content[i:])
            break
        result.append(content[i:pos])
        brace_start = pos + len(cmd_name) + 2
        if brace_start < len(content) and content[brace_start] == '{':
            inner, end_pos = extract_balanced_brace(content, brace_start)
            if inner is not None:
                cleaned = inner.replace(' ', '')
                result.append('\\' + cmd_name + '{' + cleaned + '}')
                i = end_pos
            else:
                result.append(content[pos:brace_start])
                i = brace_start
        else:
            result.append(content[pos])
            i = pos + 1
    return ''.join(result)


def fix_missing_dollar(content):
    """Fix missing opening $ before LaTeX commands after a closed math block.
    Pattern: }$ \\cmd{ -> }$ $\\cmd{ (missing $ between two math blocks)."""
    # With space: }$ \\cmd -> }$ $\\cmd
    content = re.sub(r'\}\$\s+(\\[a-zA-Z]+)', r'}$ $\1', content)
    # Without space: }$\\cmd -> }$ $\\cmd (pattern: ending $ immediately followed by \cmd)
    content = re.sub(r'\}\$(\\[a-zA-Z]+)', r'}$ $\1', content)
    # \uparrow$\\cmd etc. -> \uparrow$ $\\cmd
    content = re.sub(r'(\\(?:uparrow|downarrow|rightarrow|leftarrow|Rightarrow|Leftarrow)\$)(\\[a-zA-Z]+)', r'\1 $\2', content)
    # \downarrow$\\cdot etc.
    content = re.sub(r'(\\(?:uparrow|downarrow|rightarrow|leftarrow|Rightarrow|Leftarrow|cdot|times)\$)(\\[a-zA-Z]+)', r'\1 $\2', content)
    content = content.replace('$\\_$', '')
    content = re.sub(r'\}\$\s+(\\left\()', r'}$ $\1', content)
    # Fix }$\\left( -> }$ $\\left(
    content = re.sub(r'\}\$(\\left\()', r'}$ $\1', content)
    return content


def fix_lone_dollar_regression(content):
    """Fix regression: $ $\\cmd -> $\\cmd (lone opening $ before a valid math block).
    Also handles: text $ $\\cmd -> text $\\cmd"""
    # Pattern: a lone $ followed by space then $\cmd{...}$ (complete math block)
    # The first $ is orphaned and should be removed
    content = re.sub(r'\$\s+(\$\\[a-zA-Z][^$]*\$)', r'\1', content)
    return content


def fix_note(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    original = content

    content = fix_space_between_prefix_brace(content)
    content = fix_empty_brace_groups(content)
    content = fix_spurious_braced_ops(content)
    content = fix_grouped_cmd_spaces(content)
    content = fix_subscript_spaces_inside(content)
    content = fix_superscript_spaces_inside(content)
    content = fix_bf_spaces(content)
    content = fix_mathbf_spaces(content)
    content = fix_double_mathrm(content)

    for cmd in ['mathrm', 'mathbf', 'mathtt', 'mathsf', 'mathcal', 'mathit', 'mathbb', 'operatorname']:
        content = fix_math_cmd(content, cmd)

    content = fix_decimal_spaces_math(content)
    content = fix_missing_dollar(content)
    content = fix_lone_dollar_regression(content)

    content = re.sub(r'\{\{([^}]+)\}\}', r'{\1}', content)
    content = re.sub(r'\{\{([^}]+)\}\}', r'{\1}', content)
    content = content.replace('{ }', '')
    content = content.replace('{}', '')

    if content != original:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        return True
    return False


def main():
    fixed_count = 0
    for subj in NOTE_DIRS:
        dirpath = os.path.join(VAULT, subj)
        if not os.path.isdir(dirpath):
            continue
        for fname in sorted(os.listdir(dirpath)):
            if not fname.endswith('.md'):
                continue
            path = os.path.join(dirpath, fname)
            if fix_note(path):
                fixed_count += 1
                print(f"  Fixed: {subj}/{fname}")

    print(f"\nTotal files fixed: {fixed_count}")


if __name__ == "__main__":
    main()
