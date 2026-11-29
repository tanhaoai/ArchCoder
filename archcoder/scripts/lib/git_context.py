"""Optional, read-only Git provenance and commit-range hints for source analysis."""
from __future__ import annotations

import os
import re
import subprocess


def run(root, *args):
    return subprocess.run(
        ['git', '-C', str(root), *args], capture_output=True, timeout=15,
        env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0', 'LC_ALL': 'C'},
    )


def value(result):
    return os.fsdecode(result.stdout).strip()


def status_entries(data):
    parts=data.split(b'\0');rows=[];i=0
    while i<len(parts):
        entry=parts[i];i+=1
        if not entry:continue
        row={'status':os.fsdecode(entry[:2]),'path':os.fsdecode(entry[3:])}
        if 'R' in row['status'] or 'C' in row['status']:
            if i>=len(parts) or not parts[i]:raise ValueError('Incomplete Git rename status')
            row['previous_path']=os.fsdecode(parts[i]);i+=1
        rows.append(row)
    return rows


def capture(root):
    """No remotes/credentials or commit messages are retained in published provenance."""
    try:
        top=run(root,'rev-parse','--show-toplevel')
        if top.returncode:
            state='not-repository' if b'not a git repository' in top.stderr.lower() else 'unavailable'
            return {'state':state,'reason':'No Git repository' if state=='not-repository' else 'Git repository could not be read'}
        head=run(root,'rev-parse','--verify','HEAD')
        branch=run(root,'symbolic-ref','--quiet','--short','HEAD')
        status=run(root,'status','--porcelain=v1','-z','--untracked-files=all','--','.')
        prefix=run(root,'rev-parse','--show-prefix')
        if status.returncode or prefix.returncode:raise ValueError('Git status unavailable')
        if head.returncode and branch.returncode:raise ValueError('Git HEAD unavailable')
        changes=status_entries(status.stdout)
        return {'state':'available' if head.returncode==0 else 'unborn',
                'head':value(head) if head.returncode==0 else None,
                'branch':value(branch) if branch.returncode==0 else None,
                'source_prefix':value(prefix),'dirty':bool(changes),'status':changes}
    except FileNotFoundError:
        return {'state':'unavailable','reason':'Git executable is not installed'}
    except (OSError,subprocess.TimeoutExpired,ValueError):
        return {'state':'unavailable','reason':'Git metadata could not be read; using file inventory'}


def scoped_status(metadata, files):
    """Exclude generated/ignored-by-scope paths from published worktree provenance."""
    if 'status' not in metadata:return metadata
    prefix=metadata.get('source_prefix','')
    def relative(path):
        return path[len(prefix):] if path.startswith(prefix) else None
    rows=[]
    for row in metadata['status']:
        if any(relative(row.get(key,'')) in files for key in ('path','previous_path')):
            rows.append(row)
    return {**metadata,'status':rows,'dirty':bool(rows)}


def changed_paths(data):
    parts=data.split(b'\0');rows=[];i=0
    while i<len(parts) and parts[i]:
        code=os.fsdecode(parts[i]);i+=1
        if i>=len(parts) or not parts[i]:raise ValueError('Incomplete Git diff')
        path=os.fsdecode(parts[i]);i+=1
        row={'status':code,'path':path}
        if code.startswith(('R','C')):
            if i>=len(parts) or not parts[i]:raise ValueError('Incomplete Git rename')
            row={'status':code,'previous_path':path,'path':os.fsdecode(parts[i])};i+=1
        rows.append(row)
    return rows


def history(root, previous, current):
    """History is an optional hint; content inventories decide actual changes."""
    base=previous.get('head');head=current.get('head')
    fallback=lambda reason:{'available':False,'reason':reason,'commits':[],'paths':[]}
    if not all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{40,64}',x) for x in (base,head)):
        return fallback('No saved/current commit; compare file inventories')
    if previous.get('source_prefix')!=current.get('source_prefix'):
        return fallback('Git source scope changed; compare file inventories')
    try:
        ancestor=run(root,'merge-base','--is-ancestor',base,head)
        if ancestor.returncode:return fallback('Saved commit missing or not an ancestor (rewritten/shallow history); compare file inventories')
        diff=run(root,'diff','--no-ext-diff','--no-textconv','--relative','--find-renames','--name-status','-z',base,head,'--','.')
        log=run(root,'log','--format=%H%x09%s','--max-count=101',base+'..'+head,'--','.')
        if diff.returncode or log.returncode:return fallback('Commit range unavailable; compare file inventories')
        commits=[dict(zip(('commit','subject'),line.split('\t',1))) for line in value(log).splitlines() if line]
        return {'available':True,'base':base,'head':head,'commits':commits[:100],
                'commits_truncated':len(commits)>100,'paths':changed_paths(diff.stdout)}
    except (OSError,subprocess.TimeoutExpired,ValueError):
        return fallback('Git history unavailable; compare file inventories')
