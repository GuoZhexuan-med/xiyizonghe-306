#!/usr/bin/env python3
"""Obsidian batch review. Standard library; no background service; no Anki mutations."""
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import uuid

ROOT = Path(__file__).resolve().parents[1]
VAULT = ROOT.parent

def stamp():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds')

def read_json(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))

def save_json(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def name_ok(name):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', name):
        raise ValueError('题组编号只能含字母、数字、下划线和横线')
    return name

def validate(pack):
    qs=pack['questions']
    if not qs or len(qs)>50 or len({q['id'] for q in qs})!=len(qs):
        raise ValueError('题包须含 1–50 道题且题号不重复')
    for q in qs:
        if not re.fullmatch(r'\d{4}N\d+',q['id']) or q['type'] not in ('A','X'):
            raise ValueError('题号或题型不受支持；共用题干题须另行完整核对')
        if not q.get('verified') or not q.get('locator') or not q.get('explanation') or not q['stem'].strip():
            raise ValueError('题目缺少核对状态、题干、依据位置或解析')
        letters=[]
        for opt in q['options']:
            m=re.fullmatch(r'([A-E])\.\s*\S.*',opt)
            if not m:raise ValueError('选项格式无效：'+q['id'])
            letters.append(m[1])
        if len(letters)<4 or len(set(letters))!=len(letters):raise ValueError('选项缺失或重复')
        answer=q['answer']
        if not answer or any(x not in letters for x in answer) or len(set(answer))!=len(answer):raise ValueError('参考答案无效')
        if q['type']=='A' and len(answer)!=1:raise ValueError('单选题答案不唯一')
        source=(VAULT/q['source']).resolve()
        if VAULT.resolve() not in source.parents:raise ValueError('来源须在笔记库内')
        if hashlib.sha256(source.read_bytes()).hexdigest()!=q['source_sha256']:
            raise ValueError('来源已变化，请重新核对题包：'+q['source'])

def build(pack_path=None, sid=None, pack=None):
    pack=pack if pack is not None else read_json(pack_path)
    validate(pack)
    sid=name_ok(sid or datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d')+'-'+uuid.uuid4().hex[:8])
    page=ROOT/'题组'/f'{sid}.md'; manifest=ROOT/'数据'/'题组'/f'{sid}.json'
    if page.exists() or manifest.exists():raise ValueError('题组编号已存在，禁止覆盖作答')
    page.parent.mkdir(parents=True,exist_ok=True)
    text=[f'# {pack["title"]} · {sid}', '', '[[复习工作台/00_开始复习|返回复习入口]]', '',
          f'版本：{pack["edition"]}。共 {len(pack["questions"])} 题。先做题，再展开答案。', '',
          '## 答题区', '', '直接用 `==高亮==` 标记选项即可，多选标记多个选项；也可填写答题表。高亮后可在表中只填 `?` 表示犹豫，或 `~` 表示看过提示。两种答案同时存在时须一致。未高亮且表格空白才算未做。', '',
          '请在编辑/实时预览模式填写。保存后告诉 AI：“批改题组 '+sid+'”。只需整组提交一次。', '',
          '| 题号 | 我的答案 | 备注（可留空） |', '| --- | --- | --- |']
    for q in pack['questions']:text.append(f'| {q["id"]} |  |  |')
    text += ['', '## 连续做题', '']
    for i,q in enumerate(pack['questions'],1):
        text += [f'### {i}. {q["id"]} · {"多选" if q["type"]=="X" else "单选"}', '',q['stem'],'']
        text += ['- '+x for x in q['options']]
        text += ['', '> [!success]- 作答后展开答案与依据', '> **参考答案：'+q['answer']+'**', '> ', '> '+q['explanation'], '> ', f'> 来源：[[{q["source"][:-3]}]]，真题解析 {q["locator"]}。', '']
    text += ['## 一组结束后', '', '- 保存本页，然后让 AI 批改整组。空白题不算错题。',
             '- 批改报告会列出错题、猜对和看过提示的题；只把这些带回讲义。',
             '- 完成提交后保留本页原答；再次练习应生成新题组，不能改旧答案冒充新练习。',
             '- [[复习工作台/02_Anki衔接|用已有卡片巩固]]，无需每题新制卡。', '']
    snapshot=dict(session_id=sid,created_at=stamp(),pack=pack)
    save_json(manifest,snapshot)
    try:page.write_text('\n'.join(text),encoding='utf-8')
    except BaseException:manifest.unlink();raise
    return sid

def highlighted_answers(text, qs):
    expected={q['id']:q for q in qs};found={};current=None;fence=None
    for line in text.splitlines():
        stripped=line.strip()
        if stripped.startswith(('```','~~~')):
            marker=stripped[:3]
            if fence is None:fence=marker
            elif marker==fence:fence=None
            continue
        if fence:continue
        if re.match(r'^#{1,3} ',line):
            match=re.match(r'^### \d+\. (\d{4}N\d+) \u00b7 ',line)
            current=match[1] if match and match[1] in expected else None
            continue
        if current is None:continue
        match=re.match(r'^\s*[-*+]\s+(.*)$',line)
        if not match or '==' not in match[1]:continue
        marked=match[1].strip()
        if marked.count('==')%2 or not re.search(r'==(?!=).+?(?<!=)==',marked):
            raise ValueError('高亮标记不完整：'+current)
        plain=re.sub(r'[\s?？~～!！]+$', '', marked.replace('==','').strip())
        # Only unchanged option text inside its own question counts as a selection.
        choices=expected[current]['options']
        compact=lambda x: re.sub(r'\s+','',x)
        option=next((o for o in choices if compact(o)==compact(plain)),None)
        if option is None:raise ValueError('高亮选项与原题不一致：'+current+'，请保留原选项文字')
        letters=found.setdefault(current,[])
        if option[0] in letters:raise ValueError('选项被重复列出：'+current)
        letters.append(option[0])
    return {qid: ''.join(sorted(letters)) for qid,letters in found.items()}


def parse_answers(text, qs):
    expected={q['id']:q for q in qs};seen={};highlights=highlighted_answers(text,qs)
    for line in text.splitlines():
        if not re.match(r'^\|\s*\d{4}N\d+',line):continue
        cells=[c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells)!=3:raise ValueError('答题表须保留三列；备注中不要输入竖线')
        qid,raw,note=cells
        if qid not in expected or qid in seen:raise ValueError('答题表题号未知或重复：'+qid)
        raw=raw.upper().replace('？','?').replace('～','~').replace(' ','')
        selected=highlights.get(qid,'')
        if raw in ('','-'):
            raw=selected
        elif re.fullmatch(r'[?~]+',raw):
            if not selected:raise ValueError('只填了状态标记，还没有高亮或填写答案：'+qid)
            raw=selected+raw
        elif selected:
            table=re.match(r'[A-E]+',raw)
            if table and set(table[0])!=set(selected):
                raise ValueError('高亮与答题表答案冲突：'+qid+'，请核对后再提交')
        if not raw:seen[qid]=None;continue
        if not re.fullmatch(r'[A-E]+[?~]*',raw):raise ValueError('答案格式错误：'+qid)
        ans=re.match(r'[A-E]+',raw)[0]
        if len(set(ans))!=len(ans):raise ValueError('重复选择：'+qid)
        q=expected[qid];valid={o[0] for o in q['options']}
        if not set(ans)<=valid or (q['type']=='A' and len(ans)!=1):raise ValueError('选择与题型不符：'+qid)
        seen[qid]=dict(answer=''.join(sorted(ans)),raw=raw,uncertain='?' in raw,hinted='~' in raw,note=note)
    if set(seen)!=set(expected):raise ValueError('答题表不完整，请保留所有题号')
    if not any(seen.values()):raise ValueError('尚未填写答案，不登记练习')
    return seen


def database():
    path=ROOT/'数据'/'practice.sqlite3';path.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(path)
    c.execute('CREATE TABLE IF NOT EXISTS submissions(session_id TEXT PRIMARY KEY, collected_at TEXT NOT NULL, payload TEXT NOT NULL)')
    return c

def collect(sid):
    sid=name_ok(sid);snap=read_json(ROOT/'数据'/'题组'/f'{sid}.json');qs=snap['pack']['questions']
    answers=parse_answers((ROOT/'题组'/f'{sid}.md').read_text(),qs)
    entries=[]
    for q in qs:
        a=answers[q['id']]
        if a is None:continue
        correct=a['answer']==''.join(sorted(q['answer']))
        entries.append(dict(question=q,attempt=a,correct=correct,needs_review=(not correct or a['uncertain'] or a['hinted'])))
    payload=json.dumps(dict(snapshot=snap,entries=entries),ensure_ascii=False,sort_keys=True)
    c=database()
    try:
        with c:
            c.execute('INSERT OR IGNORE INTO submissions VALUES (?,?,?)',(sid,stamp(),payload))
            if c.execute('SELECT payload FROM submissions WHERE session_id=?',(sid,)).fetchone()[0]!=payload:
                raise ValueError('本题组已提交且答案发生变化；原记录未改。请创建新题组再次作答')
    finally:c.close()
    report(sid,entries,len(qs));queue()
    return dict(saved=True,session_id=sid,answered=len(entries),total=len(qs),correct=sum(e['correct'] for e in entries),review=sum(e['needs_review'] for e in entries))

def report(sid,entries,total):
    text=[f'# 复盘 · {sid}', '', f'[[复习工作台/题组/{sid}|查看原答]] · [[复习工作台/01_待复测|待复测队列]]', '',
          f'作答 {len(entries)}/{total}；选项匹配正确 {sum(e["correct"] for e in entries)}；需要回看 {sum(e["needs_review"] for e in entries)}。', '',
          '选项正确不等于掌握；带 ? 或 ~ 的题仍进入复测。本页统计由工具生成；AI 讲解保存在独立笔记并嵌入本页，刷新不会覆盖讲解。', '',
          '| 题号 | 原答 | 参考 | 结果 |', '| --- | --- | --- |']
    for e in entries:
        q=e['question'];a=e['attempt'];label='错题' if not e['correct'] else ('需复测' if e['needs_review'] else '本次通过')
        text.append(f'| {q["id"]} | {a["raw"]} | {q["answer"]} | {label} |')
    text+=['','## 本次需要补的内容','']
    for e in entries:
        if not e['needs_review']:continue
        q=e['question'];a=e['attempt']
        text += [f'### {q["id"]} · {q["topic"]}', '',f'你的选择：**{a["answer"]}**；参考答案：**{q["answer"]}**。','']
        if not e['correct']:
            chosen=set(a['answer']);expected=set(q['answer'])
            for label,letters in [('漏选',expected-chosen),('误选',chosen-expected)]:
                opts=[o for o in q['options'] if o[0] in letters]
                if opts:text.append(f'- {label}：'+ '；'.join(opts))
        else:
            reasons=[]
            if a['uncertain']:reasons.append('作答时不确定')
            if a['hinted']:reasons.append('看过提示')
            text.append('选项正确，仍需复测：'+'、'.join(reasons)+'。')
        text += ['', '题包简析：'+q['explanation'],'',f'核对：[[{q["source"][:-3]}]]，{q["locator"]}。',f'Anki 检索词：`{q.get("anki_search",q["topic"])}`。','']
    if any(e['needs_review'] for e in entries):
        text += ['## 针对原答的讲解','']
        if (ROOT/'讲解'/f'{sid}.md').is_file():
            text += [f'![[复习工作台/讲解/{sid}]]','']
        else:
            text += ['详细讲解尚未补充。让 AI 依据上述漏选、误选解释关键差别，并保存到 '+f'`讲解/{sid}.md`。双击批改工具只生成选项判分与题包简析。','']
    text+=['## 下一步','', '- 错因不明确时保留未知，不影响本次保存和继续学习；无需先确认错因。', '- 下次学习再回做错题，之后用同考点的新题检查迁移；当天看过答案后答对不算延迟掌握。', '- [[复习工作台/02_Anki衔接|先检索已有 Anki 卡片]]','']
    p=ROOT/'复盘'/f'{sid}.md';p.parent.mkdir(parents=True,exist_ok=True);p.write_text('\n'.join(text))

def refresh(sid):
    """Render a saved submission; never alter answers, history, or teaching notes."""
    sid=name_ok(sid)
    c=sqlite3.connect((ROOT/'数据'/'practice.sqlite3').as_uri()+'?mode=ro',uri=True)
    try:r=c.execute('SELECT payload FROM submissions WHERE session_id=?',(sid,)).fetchone()
    finally:c.close()
    if not r:raise ValueError('该题组尚未提交')
    data=json.loads(r[0])
    report(sid,data['entries'],len(data['snapshot']['pack']['questions']))
    return dict(refreshed=True,session_id=sid)


def queue():
    path=ROOT/'数据'/'practice.sqlite3';latest={}
    if path.exists():
        c=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
        try:
            for sid,when,payload in c.execute('SELECT session_id,collected_at,payload FROM submissions ORDER BY rowid'):
                for e in json.loads(payload)['entries']:latest[e['question']['id']]=(sid,when,e)
        finally:c.close()
    text=['# 待复测', '', '[[复习工作台/00_开始复习|返回入口]]', '', '这是按每题最近一次已提交结果生成的清单，不是 Anki 到期计划。建议下次学习先选 3–5 题；不强制重复调度 Anki 卡。', '', '| 题号 | 考点 | 最近提交 | 入口 |', '| --- | --- | --- | --- |']
    count=0
    for qid,(sid,when,e) in latest.items():
        if not e['needs_review']:continue
        count+=1;text.append(f'| {qid} | {e["question"]["topic"]} | {when[:10]} | [[复习工作台/复盘/{sid}|复盘]] |')
    if not count:text+=['','暂无已记录的待复测题。没有记录不代表已掌握。']
    text+=['','请 AI 从队列生成新的复测页后再作答，保留旧原答。','']
    (ROOT/'01_待复测.md').write_text('\n'.join(text));return count

def retry(sid):
    c=sqlite3.connect((ROOT/'数据'/'practice.sqlite3').as_uri()+'?mode=ro',uri=True)
    try:r=c.execute('SELECT payload FROM submissions WHERE session_id=?',(name_ok(sid),)).fetchone()
    finally:c.close()
    if not r:raise ValueError('该题组尚未提交')
    data=json.loads(r[0]);pack=data['snapshot']['pack']
    qs=[e['question'] for e in data['entries'] if e['needs_review']]
    if not qs:raise ValueError('没有需复测题，建议选不同题目检查迁移')
    pack=dict(pack,questions=qs,title=pack['title']+' · 原题回做')
    return build(pack=pack)

def collect_ready():
    results=[]
    db=ROOT/'数据'/'practice.sqlite3';submitted=set()
    if db.exists():
        c=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
        try:submitted={r[0] for r in c.execute('SELECT session_id FROM submissions')}
        finally:c.close()
    for path in sorted((ROOT/'数据'/'题组').glob('*.json')):
        sid=path.stem
        if sid in submitted:continue
        try:
            snap=read_json(path)
            page=(ROOT/'题组'/f'{sid}.md').read_text()
            try:parse_answers(page,snap['pack']['questions'])
            except ValueError as e:
                if str(e)=='尚未填写答案，不登记练习':continue
                raise
            results.append(collect(sid))
        except (ValueError,OSError,KeyError,sqlite3.Error) as e:
            results.append({'session_id':sid,'saved':False,'error':str(e)})
    queue()
    return results


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,help='测试或迁移时指定工作台目录');p.add_argument('--vault',type=Path,help='来源笔记库目录')
    sub=p.add_subparsers(dest='cmd',required=True)
    b=sub.add_parser('build');b.add_argument('--pack',required=True,type=Path);b.add_argument('--session')
    for name in ['collect','retry','refresh']:
        s=sub.add_parser(name);s.add_argument('--session',required=True)
    sub.add_parser('queue')
    sub.add_parser('collect-ready')
    args=p.parse_args();global ROOT,VAULT
    ROOT=(args.root or ROOT).resolve();VAULT=(args.vault or ROOT.parent).resolve()
    try:
        if args.cmd=='build':result={'session_id':build(args.pack,args.session)}
        elif args.cmd=='collect':result=collect(args.session)
        elif args.cmd=='retry':result={'session_id':retry(args.session)}
        elif args.cmd=='refresh':result=refresh(args.session)
        elif args.cmd=='collect-ready':result=collect_ready()
        else:result={'pending':queue()}
        print(json.dumps(result,ensure_ascii=False))
    except (ValueError,OSError,KeyError,sqlite3.Error) as e:p.exit(1,str(e)+'\n')
if __name__=='__main__':main()
