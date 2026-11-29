# ArchCoder

[English](README.md)

用架构图理解代码、设计目标，并核对实现。ArchCoder 是面向编程智能体的 Skill。它把源码和需求转成可交互的架构图，保留每个图元对应的依据。

[可以做什么](#可以做什么) · [快速开始](#快速开始) · [订单演示](#订单演示) · [常用对话](#常用对话) · [安装与升级](#安装与升级)

![订单应用的 C4 容器图，展示下单用户、Python CLI 和 SQLite 数据库](examples/archcoder-demo/docs/architecture/images/order-architecture.png)

## 可以做什么

- **逐层理解系统。** 从系统上下文进入容器、组件和代码；目录与图中使用相同名称。数据模型、行为视图和部署视图有独立入口。
- **追踪依赖与执行逻辑。** 依赖接口视图关联调用组件、操作、实现代码和源码依据；从已分析源码中识别的 LangGraph 图可展示节点、连线和状态信息。
- **对照目标与实现。** 将 To-Be 与 As-Is 并排查看，从差异定位到需求、验收条件和代码；复制稳定定位信息，继续与智能体讨论修改。
- **按需更新与离线分享。** 支持完整重新生成和基于已接受分析基线的增量更新，记录源码版本，并导出包含页面与源码证据的离线包。

## 快速开始

### 1. 安装 Skill

用 Codex、Claude Code 等编程智能体打开目标项目，把下面这段话发给它。

```text
请从 https://github.com/tanhaoai/ArchCoder 获取 ArchCoder，阅读仓库的 README，
用 archcoder/install.py 将 Skill 安装到当前项目并完成环境配置。
Codex 使用 .agents/skills/archcoder，Claude Code 使用 .claude/skills/archcoder。
其他智能体请使用当前工具支持的项目级 Skill 目录。
安装后告诉我实际安装路径和工具链检查结果。
```

如果手头已有本地源码或解压后的技能包，可以把本地路径发给智能体，也可以按下文[手动安装](#手动安装)。

### 2. 用代码或需求生成图

```text
用 ArchCoder 分析当前项目，生成有源码依据的 As-Is 架构图。
重点解释主要请求链路、状态写入和异常处理，完成检查后给我页面链接。
```

已有需求时，可以先生成 To-Be。给出需求文件、目标流程和验收条件即可。技能可用后，在 Codex 中用 `$archcoder`，在 Claude Code 中用 `/archcoder`。也可以让 Agent 读取安装目录下的 `SKILL.md`。

### 3. 在图中核对与迭代

点击组件、消息或字段来查看需求或源码。用「复制定位信息」把图中的位置发回对话。项目同时有 To-Be 和 As-Is 时，勾选「对比目标与实现」，可在同一个页面查看两种模式。

## 订单演示

这个示例用 Python CLI 和 SQLite 演示下单、模拟扣款、拒绝、状态查询和重复提交。当前实现同步扣款，目标设计先确认受理，再由消费者扣款。以下截图来自实际生成的中文页面。 [运行 demo 和生成页面](examples/archcoder-demo/docs/architecture/README.md)

### 从系统下钻到代码

从系统上下文打开「订单系统」，进入包含 Python CLI 与 SQLite 的容器图，再打开「订单应用」查看提交与扣款组件。点击可展开的组件进入代码视图；点击「订单数据库」查看其数据模型。左侧目录保留相同的主体名称，方便切换层级。

### 对照目标与实现

打开提交时序图，选择同步扣款差异。页面并排展示目标事件、当前调用、需求与实现依据。

![订单提交时序图并排显示异步目标和同步实现，在实现侧标出扣款差异](examples/archcoder-demo/docs/architecture/images/order-comparison.png)

### 查阅数据模型

查看订单与扣款记录的关联。点击表格可展开字段、约束和对应的 SQLite DDL。

![订单与扣款记录的数据模型图，右侧展开 SQLite 订单表字段和约束](examples/archcoder-demo/docs/architecture/images/order-data-model.png)

### 追到源码

在类图中点选字段或函数，展开源码依据，再打开带行号的完整文件。

![订单类图打开完整源码阅读器，并定位到订单金额字段](examples/archcoder-demo/docs/architecture/images/order-source.png)

## 常用对话

**从需求设计目标**

```text
用 ArchCoder 根据 requirements.md 生成 To-Be。
设计受理后异步扣款与重复提交处理，把验收条件关联到图中元素。
```

**按图定位修改**

```text
请修改这个位置的目标设计：[粘贴复制的定位信息]。
补充失败后的状态变化和重复请求处理，并更新相关视图。
```

**核对代码与验收条件**

```text
根据最新源码更新 As-Is，与 To-Be 对照，标出实现偏差和证据不足的项。
点开图元时显示对应需求、验收条件和源码，并给我页面链接。
```

**选择完整或增量更新**

```text
用 ArchCoder 从已保存的分析基线增量更新架构图。
检查基线之后的 Git 提交和当前未提交改动，再更新受影响的视图。
```

```text
用 ArchCoder 根据当前源码重新生成全部架构图。
完整检查声明的分析范围，并强制重新绘制全部视图。
```

明确要求重新生成时，会优先于缓存进行完整分析与重绘；明确要求增量更新时，会尽可能复用已接受的源码清单。Git 不是必需条件。页面的「源码版本」记录分析时的提交、分支和分析范围内的未提交状态。Git 历史不可用时按文件快照比较；缺少分析基线或分析范围变化时，会明确说明需要完整分析。

**分享离线结果**

```text
检查当前架构结果，完成验收后导出包含已有模式和源码证据的离线包，
告诉我同事解压后应该打开哪个文件。
```

## 安装与升级

技能目录为 [`archcoder/`](archcoder/SKILL.md)。多个项目共用时，可让 Agent 将技能安装到 Codex 的 `~/.agents/skills/archcoder` 或 Claude Code 的 `~/.claude/skills/archcoder`。 [Codex 技能](https://developers.openai.com/codex/skills) · [Claude Code 技能](https://code.claude.com/docs/en/skills)

运行需要 Python 3.11+、Java 17+、Graphviz、fontconfig 和可读取的中日韩字体。PlantUML 和 C4 随包提供，安装脚本配置 Python 包和 Chromium。首次安装通常需要联网，配置完成后可以离线生成和查看。 [系统依赖与平台验证范围](archcoder/references/platforms.md)

### 手动安装

克隆仓库或解压技能包。把下方路径换成本机的 `archcoder/install.py`，然后在目标项目根目录执行对应的命令。

```bash
# Codex
python "/path/to/archcoder/install.py" --project . --setup

# Claude Code
python "/path/to/archcoder/install.py" --dest .claude/skills/archcoder --setup
```

### 升级

升级时，让 Agent 使用新版 `install.py` 更新已安装的副本并核对依赖。安装器会备份受管理的安装，检查本地修改，并在依赖兼容时沿用现有环境。可通过迁移命令升级旧版架构资料。

架构资料保存在目标项目的 `docs/architecture/`，生成页面和离线包放在 `.cache/archcoder/`。每种模式保留一个当前页面，历史由 Git 管理。

- [双模式工作区与迁移](archcoder/references/repository-workflow.md)
- [稳定定位与复制格式](archcoder/references/element-addresses.md)
- [图内对照、反馈与实现任务](archcoder/references/workflows/review.md)
- [语言支持与解析范围](archcoder/references/analysis/language-support.md)
