#!/usr/bin/env python3
"""Install ArchCoder as a self-contained project/global skill, or create an offline ZIP."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import venv
import zipfile
from pathlib import Path

SOURCE=Path(__file__).resolve().parent
IGNORE=shutil.ignore_patterns('.venv','__pycache__','*.pyc','.DS_Store','toolchain.lock.json','.archcoder-install.json','dist')


def files(root):
    for p in sorted(root.rglob('*')):
        if p.is_file() and not any(part in {'.venv','__pycache__','dist'} for part in p.relative_to(root).parts) and p.name not in {'toolchain.lock.json','.archcoder-install.json','.DS_Store'} and p.suffix!='.pyc':
            yield p


def inventory(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files(root)}


def bootstrap(target,install_browser=True):
    env=target/'.venv';venv.EnvBuilder(with_pip=True,symlinks=os.name!='nt').create(env)
    python=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    subprocess.run([str(python),'-m','pip','install','-r',str(target/'requirements.txt')],check=True)
    if install_browser:subprocess.run([str(python),'-m','playwright','install','chromium'],check=True)
    # Inspect the receiving host; never ship another machine's runtime lock.
    subprocess.run([str(python),str(target/'run.py'),'doctor','--lock'],check=True)


def install(destination,update=False,setup=False):
    dest=Path(destination).expanduser().absolute()
    if dest.is_symlink():raise ValueError('Destination is a symlink; choose a dedicated installation directory')
    dest=dest.resolve()
    if dest==SOURCE or SOURCE.is_relative_to(dest) or dest.is_relative_to(SOURCE):raise ValueError('Destination overlaps the source package')
    backup=None
    preserve_environment=False
    if dest.exists():
        marker=dest/'.archcoder-install.json'
        if not update or not marker.is_file():raise ValueError('Destination exists; --update requires a managed ArchCoder installation')
        old=json.loads(marker.read_text())
        if old.get('name')!='archcoder' or old.get('files')!=inventory(dest):raise ValueError('Installed files were locally modified; preserve/reconcile them before updating')
        if (dest/'.venv').exists():
            same_dependencies=(dest/'requirements.txt').read_bytes()==(SOURCE/'requirements.txt').read_bytes()
            if not same_dependencies and not setup:
                raise ValueError('Dependencies changed; use --update --setup. Existing installation was preserved')
            preserve_environment=same_dependencies
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.archcoder-install-',dir=dest.parent) as temp:
        candidate=Path(temp)/'archcoder';shutil.copytree(SOURCE,candidate,ignore=IGNORE)
        if preserve_environment:
            shutil.copytree(dest/'.venv',candidate/'.venv',symlinks=True)
            if (dest/'toolchain.lock.json').exists():shutil.copy2(dest/'toolchain.lock.json',candidate/'toolchain.lock.json')
        launcher=candidate/'archcoder'
        if os.name!='nt':launcher.chmod(launcher.stat().st_mode|0o111)
        write_marker={'name':'archcoder','version':'0.4.1','files':inventory(candidate)}
        (candidate/'.archcoder-install.json').write_text(json.dumps(write_marker,indent=2)+'\n')
        if dest.exists():
            backup=dest.with_name(dest.name+'.backup-'+time.strftime('%Y%m%d-%H%M%S'))
            if backup.exists():raise ValueError('Backup already exists; retry with a new destination')
            dest.rename(backup)
        try:candidate.rename(dest)
        except Exception:
            if backup:backup.rename(dest)
            raise
    result={'installed':str(dest),'backup':str(backup) if backup else None,'setup':'not-run'}
    if preserve_environment:result['setup']='preserved'
    if setup:
        try:
            bootstrap(dest);result['setup']='passed'
        except Exception:
            if backup:
                failed=dest.with_name(dest.name+'.failed-'+time.strftime('%Y%m%d-%H%M%S'))
                dest.rename(failed);backup.rename(dest)
            raise
    return result


def archive(output):
    path=Path(output).resolve()
    if path.is_relative_to(SOURCE):raise ValueError('Write distribution archives outside the skill directory')
    path.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for p in files(SOURCE):z.write(p,Path('archcoder')/p.relative_to(SOURCE))
    return {'archive':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--project',help='Install under PROJECT/.agents/skills/archcoder')
    group.add_argument('--dest',help='Exact skill destination, e.g. ~/.codex/skills/archcoder')
    group.add_argument('--archive',help='Build a self-contained ZIP at this path')
    group.add_argument('--setup-here',action='store_true',help='Create Python environment and inspect dependencies in this package')
    p.add_argument('--update',action='store_true');p.add_argument('--setup',action='store_true',help='Install Python dependencies, Chromium, and record this host toolchain')
    args=p.parse_args(argv)
    try:
        if sys.version_info<(3,11):raise ValueError('Python 3.11+ is required')
        if args.archive:result=archive(args.archive)
        elif args.setup_here:bootstrap(SOURCE);result={'setup':'passed','skill':str(SOURCE)}
        else:result=install(Path(args.project).expanduser()/'.agents/skills/archcoder' if args.project else args.dest,args.update,args.setup)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        print('ArchCoder installation: '+str(exc)+'\nIf setup failed after copying, the installed package remains available; rerun install.py --setup-here there after fixing dependencies.',file=sys.stderr);return 1

if __name__=='__main__':sys.exit(main())
