<!-- ArchCoder generated from coverage.yaml -->
# 分析覆盖

订单 CLI 的异步扣款目标设计，覆盖接收、重复请求、状态查询与本地持久化。

状态：complete。图形与交互验收另行记录。

| 能力 | 所属 | 状态 | 证据 | 视图 | 剩余事项 |
|---|---|---|---|---|---|
| Order submission and charge | orders | covered | ev_requirements, ev_duplicate_req, ev_status_req, ev_conflict_req | overview, containers, components, checkout, order_model |  |
| Order data contract | orders | covered | ev_money_req | order_model |  |
| 持久化订单、扣款记录与状态查询 | order_db | covered | ev_duplicate_req, ev_status_req, ev_conflict_req | order_data, order_lifecycle, order_model |  |

## 逐类绘图评估

| 类型 | 要求 | 决策 | 需要回答的问题 | 图 | 依据与理由 |
|---|---|---|---|---|---|
| 系统上下文图 | 必需 | 需要绘制 | 系统边界、用户与外部依赖是什么？ | overview | Explain 系统边界、用户与外部依赖是什么？ within the declared order sample.; ev_requirements |
| 容器图 | 必需 | 需要绘制 | 逻辑应用、运行边界与存储如何协作？ | containers | Explain 逻辑应用、运行边界与存储如何协作？ within the declared order sample.; ev_requirements |
| 组件图 | 必需 | 需要绘制 | 各应用的核心职责、接口和状态由哪些组件负责？ | components | Explain 各应用的核心职责、接口和状态由哪些组件负责？ within the declared order sample.; ev_requirements |
| 类图 | 必需 | 需要绘制 | 核心逻辑与安全风险涉及哪些代码对象及其关系？ | order_model, payment_model | Explain 核心逻辑与安全风险涉及哪些代码对象及其关系？ within the declared order sample.; ev_requirements |
| 时序图 | 必需 | 需要绘制 | 核心场景如何从入口完成，失败与异步交互怎样处理？ | checkout | Explain 核心场景如何从入口完成，失败与异步交互怎样处理？ within the declared order sample.; ev_requirements |
| 状态图 | 按需 | 需要绘制 | 是否存在需要单独说明的生命周期与合法状态转换？ | order_lifecycle | 明确订单状态及转换路径。; ev_duplicate_req, ev_status_req, ev_conflict_req |
| 数据流图 | 按需 | 已有图覆盖 | 数据转换、存储或信任边界是否需要独立解释？ | checkout | 提交、金额读取与结果存储在 checkout 中有具体交互。; ev_requirements |
| 部署图 | 按需 | 不适用 | 具体环境如何承载进程、实例与网络边界？ |  | The declared example has no environment or deployment topology to model.; ev_requirements |
| 数据模型图 | 必需 | 需要绘制 | 是否存在数据库、文件或其他持久化存储，其字段、键、约束和关联规则是什么？ | order_data | SQLite 持久化字段和关系。; ev_duplicate_req, ev_status_req, ev_conflict_req |
| 活动图 | 按需 | 已有图覆盖 | 复杂分支、循环、并行与补偿流程是否需要独立解释？ | checkout | 重复、冲突和首单分支在 checkout 中有具体交互。; ev_requirements |
| 系统全景图 | 按需 | 不适用 | 范围是否跨多个独立系统及其所有者？ |  | One order-processing system; external caller is already in the context view.; ev_requirements |
| 动态协作图 | 按需 | 已有图覆盖 | 是否有时序图尚未清晰表达的协作模式？ | checkout | Checkout sequence already explains the same submission/charge collaboration.; ev_requirements |

## 代码与安全关注点

安全相关代码评估：identified；Repeated charging affects payment integrity; inspect submission and amount handling. This is a code-focus decision, not a vulnerability verdict.
- orders.py:submit (core-logic) → order_model / entity:submission；提交和查询在同一个模块内处理，覆盖扣款结果写入和状态读取。
- Order (core-logic) → order_model / entity:order；Defines the order identifier and integer amount contract.
- orders.py:submit (security-risk) → order_model / entity:submission；Handles repeated requests at the payment integrity boundary.

未分类候选文件：0。

## 源码事实提取

状态：not-run；范围：none。
解析绑定类：0；解析绑定数据表：0。
