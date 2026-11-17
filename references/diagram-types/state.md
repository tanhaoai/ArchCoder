# state — supported constructs

Notation: UML State.

围绕一个主体的合法状态与事件/守卫/动作。

Supported: initial/final, state, composite state, guard, action, failure, cancel/resume.

历史节点和正交区域允许原生表示但需要专门审查，不宣称自动验证可达性。

起点：[state template](../../assets/templates/plantuml/state.puml)。共享实体/别名/证据先登记到模型和 manifest。局部语义只编辑原生源文件，不把每条消息或状态再复制到共享 YAML。

验收：检查方向、标签、所属边界、符号与来源；查看成图后修订源文件。机器检查只覆盖 Schema、共享映射和声明的受限约定；原生渲染器解释局部工程符号。未自动检查的高级构造写入检查报告。
