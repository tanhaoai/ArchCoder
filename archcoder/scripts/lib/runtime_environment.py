"""Host-specific dependency discovery; detection is not cross-platform certification."""
import platform
import re
import shutil


def java_major(description):
    match = re.search(r'(?:version\s+"?|(?:openjdk|java)\s+)(\d+)', description)
    return int(match[1]) if match else None


def inspect_host():
    system = platform.system()
    hints = {
        'Darwin': 'Install Java 17+, Graphviz and fontconfig for this Mac; expose java, dot and fc-match on the Agent PATH.',
        'Linux': 'Install Java 17+, Graphviz, fontconfig and CJK fonts for this distribution. Chromium also needs its distribution-specific shared libraries.',
        'Windows': 'Install Java 17+, Graphviz and fontconfig for Windows, including fc-match.exe and readable CJK fonts. Expose their executable directories on the Agent PATH; a normal Windows installation does not include fontconfig.',
    }
    commands = {name: shutil.which(command) for name, command in
                [('java', 'java'), ('graphviz', 'dot'), ('fontconfig', 'fc-match'), ('git', 'git')]}
    failures = [f'Missing {name} executable on PATH. {hints.get(system, "This host has no documented setup procedure.")}'
                for name in ('java', 'graphviz', 'fontconfig') if not commands[name]]
    if system not in hints:
        failures.append('Unsupported host system: ' + system + '; validate a supported environment before generation.')
    return {'system': system, 'architecture': platform.machine(), 'executables': commands,
            'setup_hint': hints.get(system, 'No documented setup procedure.'),
            'git_available': commands['git'] is not None,
            'notes': [] if commands['git'] else ['Git is unavailable; install it before repository source analysis.'],
            'failures': failures}
