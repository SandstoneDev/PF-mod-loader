"""Offline Markdown audit of one language tree of the wiki (wiki/en or wiki/ru). No network or changes outside
the wiki work area. Links to the same page of the other language (../ru/x.md, ../en/x.md) are allowed."""
from pathlib import Path
from urllib.parse import unquote, urlsplit
import argparse
import hashlib
import json
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[2]

def prose(body):
    return re.sub(r'^```[^\n]*\n.*?^```\s*$', '', body, flags=re.M | re.S)

def slug(s):
    s = re.sub(r'[`*_]', '', s).lower()
    return ''.join(c for c in s if c in '-_ ' or unicodedata.category(c)[0] in 'LN').replace(' ', '-')

def anchors(body):
    result=set()
    counts={}
    for h in re.findall(r'^#{1,6}\s+(.+?)\s*#*$', prose(body), re.M):
        s=slug(h)
        n=counts.get(s,0)
        result.add(s if n == 0 else f'{s}-{n}')
        counts[s]=n+1
    return result

def inspect(tree, root=None):
    root=(root or tree).resolve()
    errors=[]
    warnings=[]
    files=sorted(p for p in tree.rglob('*') if p.is_file())
    md={p.resolve():p.read_text(encoding='utf-8-sig') for p in files if p.suffix=='.md'}
    graph={p:set() for p in md}
    external=set()
    links=0
    for p in files:
        if p.is_symlink() or p.suffix not in {'.md','.json'}:
            errors.append(f'Unexpected public file: {p.name}')
    for p,body in md.items():
        rel=p.relative_to(tree.resolve()).as_posix()
        clean=prose(body)
        if '\u2014' in clean:
            errors.append(f'{rel}: long dash in prose')
        if re.search(r'(?:[A-Z]:[\\/]|file://|/Users/|/home/|C:/Users/)', body):
            errors.append(f'{rel}: machine-specific path')
        if not re.search(r'^# ',body,re.M) or not re.search(r'Проверено:|Checked:|Reviewed:',body):
            errors.append(f'{rel}: missing title or review date')
        if rel not in {'README.md','sources.md','templates.md','maintenance.md','CONTRIBUTING.md'}:
            if not re.search(r'sources\.md#s-[a-z0-9-]+',body):
                errors.append(f'{rel}: missing source ID')
        if '[[' in clean:
            errors.append(f'{rel}: unsupported Obsidian link')
        for target in re.findall(r'!?\[[^\]\n]+\]\(([^)\n]+)\)',clean):
            target=target.strip().strip('<>')
            links+=1
            u=urlsplit(target)
            if u.scheme in {'https','http'}:
                external.add(target)
                continue
            if u.scheme:
                errors.append(f'{rel}: unsupported URL scheme {u.scheme}')
                continue
            dest=(p.parent / unquote(u.path)).resolve() if u.path else p
            if dest != root and root not in dest.parents:
                errors.append(f'{rel}: escapes public tree: {target}')
                continue
            if not dest.is_file():
                errors.append(f'{rel}: missing target: {target}')
                continue
            if dest in md:
                graph[p].add(dest)
                if u.fragment and unquote(u.fragment) not in anchors(md[dest]):
                    errors.append(f'{rel}: missing anchor: {target}')
    home=(tree/'README.md').resolve()
    reachable=set()
    queue=[home]
    while queue:
        p=queue.pop()
        if p in reachable:
            continue
        reachable.add(p)
        queue.extend(graph.get(p,set())-reachable)
    for p in md:
        if p not in reachable:
            errors.append(f'Orphan: {p.name}')
    try:
        ledger=json.loads((tree/'source-ledger.json').read_text(encoding='utf-8'))
        for row in ledger['sources']:
            if row['id'].lower() not in anchors(md[(tree/'sources.md').resolve()]):
                errors.append(f"Missing catalog entry {row['id']}")
            for src in row['files']:
                if not re.fullmatch('[a-f0-9]{64}',src['sha256']):
                    errors.append(f"Invalid hash: {src['path']}")
                if src['locator'] and not src['line']:
                    errors.append(f"Missing source locator: {src['path']}")
    except (KeyError,ValueError,OSError) as exc:
        errors.append(f'Invalid source ledger: {exc}')
    return dict(schema=1,date='2026-11-27',markdown_pages=len(md),public_files=len(files),
                links_checked=links,reachable_pages=len(md.keys() & reachable),errors=errors,
                warnings=warnings,external_links=sorted(external),
                external_check='Not performed by offline audit; see docs/wiki/WEB_RESEARCH.md.',
                scope='Structure/style/provenance metadata only. No game execution or legal clearance.')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--tree',type=Path,default=ROOT/'wiki'/'en')
    parser.add_argument('--root',type=Path,default=None,help='folder that holds both language trees (default: the parent of --tree)')
    parser.add_argument('--out',type=Path,default=ROOT/'work/wiki/link-content-audit.json')
    parser.add_argument('--metadata-only',action='store_true',help='Public clone: validate catalog, skip unavailable private source contents')
    args=parser.parse_args()
    report=inspect(args.tree, args.root or args.tree.resolve().parent)
    # Drift is visible but not automatically accepted by regenerating metadata.
    drift=[]
    ledger=json.loads((args.tree/'source-ledger.json').read_text(encoding='utf-8'))
    for row in ([] if args.metadata_only else ledger['sources']):
        for src in row['files']:
            p=ROOT/src['path']
            if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=src['sha256']:
                drift.append(src['path'])
    report['source_drift']=sorted(set(drift))
    report['source_check']='metadata only; raw evidence unavailable' if args.metadata_only else 'local SHA256 comparison'
    report['passed']=not report['errors'] and not report['source_drift']
    out=args.out.resolve()
    allowed=(ROOT/'work/wiki').resolve()
    if out != allowed and allowed not in out.parents:
        raise SystemExit('Audit output must stay inside work/wiki')
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('passed','markdown_pages','links_checked','reachable_pages','errors','source_drift')},ensure_ascii=True))
    raise SystemExit(0 if report['passed'] else 1)

if __name__=='__main__':
    main()
