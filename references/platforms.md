# Agent runtime setup and platform validation

## Common invocation

Locate Python 3.11+ using the Agent's available process tools. Execute Python and the
installed `run.py` as separate arguments, followed by the requested subcommand and
arguments. Preserve the target project's working directory, or supply `--project-root`
before the subcommand. Pass paths containing spaces or non-ASCII text as single arguments.

`run.py` selects `.venv/bin/python` on macOS/Linux and `.venv/Scripts/python.exe` on
Windows. It enables UTF-8, forwards the exit code and reports missing setup. No shell
activation, POSIX shell or executable bit is required. The extensionless `archcoder`
file is only an optional macOS/Linux wrapper. Scripts inside `scripts/` remain internal
tools and can be invoked with the installed environment when their workflow requires it.

For installation, run the package's `install.py` with a detected Python interpreter.
Use its `--help` to choose project/destination, setup or managed update. Installation
creates the host's own virtual environment and installs host-specific Chromium.
Do not move a virtual environment or reuse another host's toolchain lock.

## Host dependencies

| Host | Required local tools and checks |
|---|---|
| macOS | Python 3.11+, Java 17+, Graphviz, fontconfig and readable CJK fonts. Check tools on the Agent's PATH. |
| Linux | The same tools and CJK fonts, plus the distribution's Chromium shared libraries. Verify a real headless launch. |
| Windows | Native Python and Java 17+, Graphviz and fontconfig with `fc-match.exe` on PATH. Fontconfig is not supplied by Windows; verify it can resolve readable font files. A POSIX shell is not required. |

Git is needed for repository source discovery. Python package dependencies are pinned
in `requirements.txt`. PlantUML/C4 ship with the skill; Java, Graphviz and fontconfig
are installed on the receiving host. Keep OS package installation within the task's
authorization and available permissions.

Python AST extraction uses the standard library. SQLGlot and JS/TS Tree-sitter are optional
adapters with separate pinned requirement files; install only needed adapters into the
receiving skill environment. See [source extraction](analysis/source-extraction.md).
Missing or incompatible wheels remain explicit extraction gaps; never ship a copied venv.

Run `doctor --lock` through `run.py` after setup. It reports the OS/architecture,
resolved tool paths, Java version, Python packages, font resolution and actual Chromium
launch. Resolve every failure before generation. A failed diagnostic lock cannot be
used to render. A different OS/architecture requires a fresh lock.

Font fallback may differ by host. Inspect the recorded `resolved_family`, the actual
Chinese text and diagram layout; successful font lookup alone is not visual acceptance.

## Validation scope

macOS has real installation-path, Python entry, toolchain and rendering/browser checks.
Linux also has real entry-point, native virtual-environment, Unicode path/argument and
UTF-8 tests in an offline Python 3.12 container; full Linux rendering/browser setup has
not been certified. Windows has simulated path/dependency tests, with no native run yet.
Report the checks actually performed on the user's host.

On a new host, complete setup, invoke `run.py --help`, run `doctor --lock`, then generate
the bundled order demo in an isolated workspace using `scripts/demo.py`. Render both
modes through `run.py`; inspect Chinese labels and native diagrams, record image reviews,
run browser checks and package checks. Include a destination with spaces and non-ASCII
characters. Run `tests/integration/test_platform_runtime.py` with the skill environment
for launcher and dependency detection regressions. Report failed or unrun steps
explicitly; generating HTML alone does not certify the platform.
