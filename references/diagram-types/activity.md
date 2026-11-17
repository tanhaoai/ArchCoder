# activity — supported constructs

Notation: PlantUML new Activity.

动作、判断合并、循环、并行分叉汇合与分区。

Supported: start/stop, if/else/endif, repeat/while, fork/fork again/end fork, partition.

判断合并与并行汇合语义分开；不通过普通箭头替代同步。

起点：[activity template](../../assets/templates/plantuml/activity.puml)。共享实体/别名/证据先登记到模型和 manifest。局部语义只编辑原生源文件，不把每条消息或状态再复制到共享 YAML。

验收：检查方向、标签、所属边界、符号与来源；查看成图后修订源文件。机器检查只覆盖 Schema、共享映射和声明的受限约定；原生渲染器解释局部工程符号。未自动检查的高级构造写入检查报告。
