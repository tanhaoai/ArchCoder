"""Portable Agent entry point; invoke with Python, without activating a shell environment."""
import os
from pathlib import Path
import subprocess
import sys


def environment_python(root, system=None):
    system = os.name if system is None else system
    return Path(root) / '.venv' / ('Scripts/python.exe' if system == 'nt' else 'bin/python')


def main(argv=None):
    if sys.version_info < (3, 11):
        print('ArchCoder requires Python 3.11 or newer.', file=sys.stderr)
        return 2
    root = Path(__file__).resolve().parent
    python = environment_python(root)
    if not python.is_file():
        print('ArchCoder environment is missing: ' + str(python) +
              '\nAsk the Agent to complete setup using install.py before running this skill.', file=sys.stderr)
        return 2
    # Preserve the caller's working directory and pass paths/arguments without a shell.
    # UTF-8 applies to Python file defaults as well as child Python processes on Windows.
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
    try:
        return subprocess.run([str(python), '-X', 'utf8', str(root / 'scripts/archcoder.py'),
                               *(sys.argv[1:] if argv is None else argv)], env=env).returncode
    except OSError as exc:
        print('Cannot start the installed ArchCoder environment: ' + str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
