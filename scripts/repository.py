#!/usr/bin/env python3
"""Run the skill from a repository root; keep authored inputs separate from builds."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import blueprints
from lib.authoring import presentation_lock
from lib.common import inside, output, read_yaml, write_json, write_yaml
from lib.validation import validate_bundle

AUTHOR = 'docs/architecture'
BUILD = '.cache/architecture-blueprints'
INPUT_DIRS = ('model', 'sources', 'styles')
INPUT_FILES = ('project.yaml', 'presentation.lock.yaml')
MARKER = '.repository-build.json'


def locations(project_root):
    repo = Path(project_root).resolve()
    return repo, inside(repo, AUTHOR), inside(repo, BUILD)


def configure(repo):
    path = repo / '.gitignore'
    current = path.read_text() if path.exists() else ''
    rules = ['/.cache/architecture-blueprints/',
             '/.agents/skills/archcoder']
    missing = [rule for rule in rules if rule not in current.splitlines()]
    if missing:
        path.write_text(current.rstrip('\n') + '\n\n# ArchCoder: local builds and skill links\n'
                        + '\n'.join(missing) + '\n')


def initialize(repo, project, mode):
    repo, author, build = locations(repo)
    if not (author / 'project.yaml').exists():
        if author.exists() and any(author.iterdir()):
            raise ValueError('docs/architecture is nonempty; migrate its inputs explicitly')
        blueprints.prepare(SimpleNamespace(output=str(author), project=project or repo.name,
                                          mode=mode, theme='editorial-light'))
    configure(repo)
    return {'author': str(author), 'build': str(build), 'note': 'Author inputs belong in Git; build output is ignored.'}


def stage(repo):
    """Validate canonical evidence and link the preview to the sole authoring tree."""
    repo, author, build = locations(repo)
    model, manifest, errors = validate_bundle(author)
    if errors:
        raise ValueError('\n'.join(errors))
    blueprints.verify_presentation(author)
    marker = build / MARKER
    if build.exists() and any(build.iterdir()) and not marker.is_file():
        raise ValueError('Build directory is not owned by repository.py; refusing to overwrite it')
    if marker.exists() and json.loads(marker.read_text()).get('author') != AUTHOR:
        raise ValueError('Build ownership marker differs')
    build.mkdir(parents=True, exist_ok=True)
    # Only references live in the preview; canonical inputs are never copied.
    old_docs = json.loads(marker.read_text()).get('documents', []) if marker.exists() else []
    documents = [p.name for p in author.glob('*.md')]
    names = [*INPUT_DIRS, *INPUT_FILES, *documents]
    # Preflight every legacy copy before removing anything; preserve divergent edits.
    for name in set(names) | set(old_docs):
        if Path(name).name != name:
            raise ValueError('Invalid input document name')
        target, source = build / name, author / name
        if target.is_symlink():
            if target.resolve() != source.resolve():
                raise ValueError(f'Unexpected input reference: {target}')
        elif target.exists():
            def contents(path):
                if path.is_file():
                    return {'': path.read_bytes()}
                return {str(p.relative_to(path)): p.read_bytes()
                        for p in path.rglob('*') if p.is_file()}
            if not source.exists() or contents(target) != contents(source):
                raise ValueError(f'Divergent legacy input: {target}; reconcile with {source} first')
    for name in set(names) | set(old_docs):
        target, source = build / name, author / name
        if target.is_symlink():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
        if name in names and source.exists():
            target.symlink_to(os.path.relpath(source, build), target_is_directory=source.is_dir())
    write_json(marker, {'author': AUTHOR, 'documents': documents, 'input_mode': 'references'})
    # Remove only obsolete generated view files, never source material.
    current = {v['id'] for v in manifest['views']}
    previous = build / 'build-manifest.json'
    if previous.exists():
        for vid in set(json.loads(previous.read_text()).get('views', {})) - current:
            for suffix in ('.svg', '.dark.svg', '.png'):
                inside(build, f'rendered/{vid}{suffix}').unlink(missing_ok=True)
            inside(build, f'views/{vid}.html').unlink(missing_ok=True)
    return build


def main(argv=None):
    print('Legacy repository.py commands are retired. Use scripts/archcoder.py; for an old workspace run archcoder.py migrate first.',file=sys.stderr)
    return 2


def legacy_main(argv=None):
    # Retained only for reading/migration tests; never exposed as a command entrypoint.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['init', 'render', 'check', 'review', 'package', 'lock-presentation'])
    parser.add_argument('--project-root', default='.')
    parser.add_argument('--project')
    parser.add_argument('--mode', choices=['as-is', 'to-be'], default='as-is')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--only', action='append')
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--view', action='append')
    parser.add_argument('--verdict', choices=['pass', 'fail'])
    parser.add_argument('--note')
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args(argv)
    try:
        repo, author, build = locations(args.project_root)
        if args.command == 'init':
            result = initialize(repo, args.project, args.mode)
        elif args.command == 'lock-presentation':
            if not (author / 'project.yaml').is_file():
                raise ValueError('Run init and author the project first')
            write_yaml(author / 'presentation.lock.yaml', presentation_lock())
            result = {'locked': str(author)}
        else:
            if args.command == 'review' and not (args.view and args.verdict and args.note):
                raise ValueError('review requires --view, --verdict and --note')
            build = stage(repo)
            args.bundle = str(build)
            args.theme = None
            result = getattr(blueprints, args.command)(args)
            if args.command == 'render':
                # Persist acceptance failures too; diagnostic rendering is not a pass.
                result['acceptance'] = blueprints.check(args)['status']
                result['homepage'] = str(build / 'index.html')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(bool(result.get('failed') or result.get('status') == 'failed'
                        or result.get('acceptance') == 'failed'))
    except (ValueError, OSError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
