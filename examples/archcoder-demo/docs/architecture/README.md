# ArchCoder 订单示例

## 运行订单 CLI

在仓库根目录用 Python 运行下单、重复请求、拒绝和查询。订单金额使用整数最小货币单位，重复提交会返回第一次保存的结果。

```bash
python examples/archcoder-demo/orders.py submit order-101 1990
python examples/archcoder-demo/orders.py submit order-101 1990
python examples/archcoder-demo/orders.py submit order-102 500 --decline
python examples/archcoder-demo/orders.py status order-102
```

数据库默认写到 demo 的 `.cache/demo/orders.sqlite3`。可在子命令前传 `--db PATH` 选择另一份数据库。改变已有订单的金额会收到冲突错误。

## 生成页面

在仓库根目录运行。安装脚本会配置运行环境。这个 demo 的 As-Is 还使用 SQL 解析器核对 SQLite DDL。 [系统依赖](../../../../README.zh-CN.md#安装与升级)

```bash
python archcoder/install.py --setup-here
archcoder/.venv/bin/python -m pip install -r archcoder/requirements-extraction.txt
python archcoder/run.py --project-root examples/archcoder-demo render --mode as-is
python archcoder/run.py --project-root examples/archcoder-demo render --mode to-be
```

Windows 使用 `archcoder\.venv\Scripts\python.exe` 安装 SQL 解析器。

## 查看页面

[打开当前实现](../../.cache/archcoder/as-is/index.html) · [打开目标设计](../../.cache/archcoder/to-be/index.html)

从系统上下文点击「订单系统」，逐层进入「订单应用」及其组件代码。点击「订单数据库」可打开数据模型；左侧按系统级、容器级、组件级、代码级、行为视图和数据模型组织入口。

在左侧「行为视图」中选择「提交与扣款」时序图，勾选「对比目标与实现」，中心立即显示左侧目标设计、右侧当前实现。
图区上方可切换「差异」「待确认」或「全部」，目标侧标出缺失内容，实现侧标出错误、额外实现与偏差，黄色三角提醒表示待确认，红色圆形提醒表示差异。页面不显示顺序编号，点击「复制定位信息」可获取稳定图标识、元素键及证据版本。点击图上标记后，两侧高亮对应元素；
每列图头的定位按钮可居中选中元素，每列切图都留在当前页面。
页面只展示当前需求和代码结果，旧生成版本已清理，历史由 Git 管理。误报可直接消除并恢复，处理结果保存在当前浏览器。
图下方列出属性的目标值与实现值，左右对应展示需求与源码依据，已有验证记录与版本信息收纳在折叠区。
属性逐项显示一致或不一致，需求与验收条件、源码片段并排展示。
类图中展开源码证据后，点击「查看完整代码」可在页内阅读完整文件并定位证据行。
图例收纳在图区下方，原生 SVG 导出保留完整图例。

As-Is 数据模型图关联 SQLite 表、外键和约束，状态图解释同步事务及查询可见的结果。
To-Be 以持久化的待扣款订单交给消费者，并在受理后返回。扣款结果来自本地模拟。

## 更新演示

源码或需求变动后，让智能体重新分析并接受分析基线，再渲染对应模式。明确要求完整重新生成时，完成全范围分析后使用 `render --mode MODE --force`；清理当前模式的旧构建并重绘可使用 `--clean`。增量分析可用 `update-plan --mode MODE --strategy incremental` 查看影响范围。页面「源码版本」显示本次分析记录的 Git 信息；未配置 Git 时按文件快照比较。

README 中的四张截图来自当前生成页面：容器图、提交时序对照、订单表详情，以及类图内的完整源码阅读器。中英文 README 共用这些中文界面截图。
