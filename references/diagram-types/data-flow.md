# data-flow — supported constructs

Notation: Yourdon / DeMarco (restricted).

外部实体矩形、处理圆形、双线存储、具名方向流。

Supported: external, process, store, named-flow, explicit level, parent I/O balancing.

不允许外部实体直达存储或存储直连；输入输出缺失的过程失败。

起点：[data-flow schema](../../assets/schemas/data-flow.schema.json)。共享实体/别名/证据先登记到模型和 manifest。局部语义只编辑原生源文件，不把每条消息或状态再复制到共享 YAML。

验收：检查方向、标签、所属边界、符号与来源；查看成图后修订源文件。机器检查只覆盖 Schema、共享映射和声明的受限约定；原生渲染器解释局部工程符号。未自动检查的高级构造写入检查报告。
