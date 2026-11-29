# ArchCoder

[简体中文](README.zh-CN.md)

Use architecture diagrams to understand code, design changes, and review implementations. ArchCoder is a skill for coding agents. It turns source code and requirements into interactive diagrams and links diagram elements to their evidence.

[What you can do](#what-you-can-do) · [Quick start](#quick-start) · [Order demo](#order-demo) · [Example prompts](#example-prompts) · [Installation and upgrades](#installation-and-upgrades)

![C4 container diagram showing the customer, Python CLI, and SQLite database](examples/archcoder-demo/docs/architecture/images/order-architecture.png)

## What you can do

- **Explore a system in layers.** Move from system context to containers, components, and code, with matching names in the directory and diagrams. Data models, behavior views, and deployment views have separate entries.
- **Trace dependencies and execution.** Dependency interface views connect consuming components, operations, implementation code, and source evidence. LangGraph views identified from analyzed source show nodes, edges, and state information.
- **Compare design and implementation.** View To-Be and As-Is side by side, trace differences to requirements, acceptance criteria, and code, and copy stable references to discuss changes with your agent.
- **Update and share offline.** Regenerate everything or update from an accepted analysis baseline, record the analyzed source version, and export an offline package with pages and source evidence.

## Quick start

### 1. Install the skill

Open the project where you want to use ArchCoder in Codex, Claude Code, or another coding agent. Send the agent this prompt.

```text
Get ArchCoder from https://github.com/tanhaoai/ArchCoder and read the repository README.
Use archcoder/install.py to install the skill in this project and set up its environment.
For Codex, use .agents/skills/archcoder. For Claude Code, use .claude/skills/archcoder.
For other agents, use the project-level skill directory supported by the current tool.
Report the installation path and toolchain check results.
```

If you already have a local checkout or an extracted skill package, give the agent its path or follow the [manual installation steps](#manual-installation).

### 2. Generate diagrams from code or requirements

```text
Use ArchCoder to generate As-Is diagrams for this project, backed by source evidence.
Focus on the main request paths, state writes, and error handling.
Run the checks and give me links to the generated pages.
```

To start from requirements, ask for a To-Be design and provide the requirements, intended workflow, and acceptance criteria. Once the skill is available, invoke it with `$archcoder` in Codex or `/archcoder` in Claude Code. You can also ask the agent to read `SKILL.md` in the installation directory.

### 3. Review and iterate in the diagram

Select a component, message, or field to see its requirements or source evidence. Use **Copy reference** (「复制定位信息」) to share the exact diagram location with the agent. When a project has both To-Be and As-Is diagrams, enable **Compare target and implementation** (「对比目标与实现」) to see them side by side.

## Order demo

The demo uses a Python CLI and SQLite to submit orders, simulate successful and declined payments, look up status, and handle duplicate submissions. The As-Is implementation charges synchronously. The To-Be design acknowledges the order first and leaves charging to a consumer. The screenshots show the demo in Chinese. [Run the demo and generate its pages (Chinese)](examples/archcoder-demo/docs/architecture/README.md)

### Drill from system to code

Open 「订单系统」 (Order system) from the system context to see the Python CLI and SQLite containers, then open 「订单应用」 (Order application) to inspect submission and payment components. Expand a component to reach its code view, or open 「订单数据库」 (Order database) to inspect its data model. The sidebar keeps the same subject names across levels.

### Compare target and implementation

Open the checkout sequence diagram and select the payment timing difference. The reader shows the target event and current call side by side, with the relevant requirements and source evidence.

![Checkout sequence diagrams showing the asynchronous design, synchronous implementation, and payment differences marked on the implementation](examples/archcoder-demo/docs/architecture/images/order-comparison.png)

### Explore the data model

Inspect how orders relate to payment records. Select a table to view its fields, constraints, and SQLite DDL evidence.

![Order and payment data model with the orders table fields and constraints open](examples/archcoder-demo/docs/architecture/images/order-data-model.png)

### Trace a diagram element to source

Select a field or function in the class diagram and open its evidence. The complete file opens with line numbers and highlights the referenced line.

![Source reader showing the order amount field highlighted in orders.py](examples/archcoder-demo/docs/architecture/images/order-source.png)

## Example prompts

**Design from requirements**

```text
Use ArchCoder to create a To-Be design from requirements.md.
Design asynchronous charging after order acceptance and handle duplicate requests.
Link each acceptance criterion to the relevant elements.
```

**Change a specific diagram element**

```text
Update the target design at [paste the copied reference].
Describe state transitions after a failure and how duplicate requests are handled.
Update the affected diagrams.
```

**Review code against acceptance criteria**

```text
Update the As-Is diagrams from the latest source and compare them with To-Be.
Flag deviations and places where evidence is missing. Show the relevant requirements,
acceptance criteria, and source when I select an element. Send links to the pages.
```

**Choose full or incremental updates**

```text
Use ArchCoder to incrementally update the diagrams from the saved analysis baseline.
Inspect subsequent Git commits and current uncommitted changes, then update affected views.
```

```text
Use ArchCoder to regenerate all architecture diagrams from the current source.
Perform a full scoped analysis and force every view to render again.
```

Explicit regeneration takes precedence over caching; explicit incremental updates reuse
an accepted source inventory when possible. Git is optional. The reader's **源码版本**
section records the analyzed commit, branch and scoped dirty state when available.
Without usable Git history, updates compare file snapshots. Missing analysis baselines
or a changed analysis scope require full analysis and are reported as such.

**Share an offline copy**

```text
Check the current architecture and export an offline package with the available modes
and source evidence. Tell my teammates which file to open after extracting it.
```

## Installation and upgrades

The skill lives in [`archcoder/`](archcoder/SKILL.md). To use it across several projects, install it at `~/.agents/skills/archcoder` for Codex or `~/.claude/skills/archcoder` for Claude Code. [Codex skills](https://developers.openai.com/codex/skills) · [Claude Code skills](https://code.claude.com/docs/en/skills)

ArchCoder requires Python 3.11+, Java 17+, Graphviz, fontconfig, and readable CJK fonts. PlantUML and C4 are bundled. The installer sets up Python packages and Chromium. Initial setup typically needs internet access. After setup, you can generate and view diagrams offline. [System requirements and platform validation](archcoder/references/platforms.md)

### Manual installation

Clone the repository or extract the skill package. Replace the placeholder with the local path to `archcoder/install.py` and run the command for your agent from the target project root.

```bash
# Codex
python "/path/to/archcoder/install.py" --project . --setup

# Claude Code
python "/path/to/archcoder/install.py" --dest .claude/skills/archcoder --setup
```

### Upgrades

Ask the agent to use the new version of `install.py` to update the installed copy and check its dependencies. The installer backs up managed installations, checks for local changes, and reuses a compatible environment. Use the migration command to upgrade older architecture workspaces.

Source architecture files live in `docs/architecture/` in the target project. Generated pages and offline packages go in `.cache/archcoder/`. Each mode has one current set of pages. Git tracks history.

- [Dual-mode workspace and migration](archcoder/references/repository-workflow.md)
- [Stable references and copy format](archcoder/references/element-addresses.md)
- [Comparison, feedback, and implementation tasks](archcoder/references/workflows/review.md)
- [Language support and parser coverage](archcoder/references/analysis/language-support.md)
