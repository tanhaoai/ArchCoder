from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import yaml

SKILL = Path(__file__).resolve().parents[2]
KINDS = ("component", "sequence", "state", "data-flow", "container", "deployment", "er", "activity", "class", "context", "landscape", "dynamic")
TYPED = {"data-flow"}
STRATEGY_BY_KIND={kind:('presentation' if kind in {'component','container','deployment','context','landscape'} else 'notation-enhanced' if kind in TYPED else 'strict-semantic') for kind in KINDS}


def read_yaml(path):
    path = Path(path)
    if path.stat().st_size > 4_000_000:
        raise ValueError(f"YAML exceeds 4 MB: {path.name}")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def write_yaml(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding="utf-8")


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inside(root, relative):
    root = Path(root).resolve()
    candidate = (root / relative).resolve()
    if Path(relative).is_absolute() or '..' in Path(relative).parts:
        raise ValueError(f"Path escapes package: {relative}")
    if not candidate.is_relative_to(root):
        # The repository preview may read only exact canonical input references.
        author = root.parent.parent / 'docs/architecture'
        part = Path(relative).parts[0]
        allowed = part in {'model', 'sources', 'styles', 'project.yaml', 'presentation.lock.yaml'} or part.endswith('.md')
        expected = author / relative
        if not (root.name == 'architecture-blueprints' and root.parent.name == '.cache'
                and (root / '.repository-build.json').is_file() and allowed
                and (root / part).is_symlink()
                and (root / part).resolve() == (author / part).resolve()
                and candidate == expected.resolve()
                and candidate.is_relative_to(author.resolve())):
            raise ValueError(f"Path escapes package: {relative}")
    return candidate


def output(root, relative):
    candidate = inside(root, relative)
    if not candidate.is_relative_to(Path(root).resolve()):
        raise ValueError(f"Output cannot overwrite canonical inputs: {relative}")
    candidate.parent.mkdir(parents=True, exist_ok=True)
    return candidate


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(argv, *, cwd=None, timeout=60, env=None):
    result = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise ValueError(f"{Path(argv[0]).name} failed ({result.returncode}): {(result.stderr or result.stdout)[-1800:]}")
    return result.stdout.strip() or result.stderr.strip()


def is_c4(view):
    """Context/container or an explicitly declared C4 professional notation."""
    return view['kind'] in {'context', 'container', 'landscape'} or view.get('notation', '').startswith('C4')
