# 数据模型图

替代原 ER 图，对外统一使用“数据模型图”。内部 `kind: er`、文件路径和稳定实体 ID 保持兼容；不新增图种。采用 PlantUML IE / Crow’s Foot 记法。

图名用概括数据域或关系的名词短语，例如「资料版本与校验记录」和「资料与记忆映射」。同一数据库可以有多张主题图。表清单放在图中，业务问题写入 `scope`。

## 何时必须绘制

范围内存在数据库、持久化文档/集合、文件、键值记录或持久化索引时，必须绘制对应数据模型图。缓存可重建不等于没有持久化。读取 DDL、迁移、ORM 映射、序列化结构和实际读写路径，区分声明约束与应用层规则。

在 coverage.yaml 的 discovery 中将存储登记为 `kind: store`，填写 `persistence: persistent|transient|unknown` 和 `evidence_refs`。仅进程内状态可填 transient，并用 reason 解释。未知状态保留覆盖缺口。每个持久化存储关联的 obligation 包含 `diagram_needs: [er, ...]`，指向相关数据模型图；er 评估必须 required，不能由类图代替。多个存储按业务域/独立问题合理拆分，不强制每个存储单独一张图。

系统级 As-Is 中，各表或文件记录以 `parent` 关联所属存储。数据模型的
`parent_view` 可指定容器图，`parent_entity` 可指定存储；图中至少画出一项该存储
拥有的表或记录。跨存储视图可以省略 `parent_entity`，由图中记录的实际归属推导入口。
容器图上的对应存储可展开数据模型。

## 图与点击详情的分工

- 图中：表名（或集合/文档/文件记录名）、关键字段、PK/FK、非空 `*`（原生必填属性符号）、Crow’s Foot 关系。选择 PK、FK 及少量解释业务含义的关键字段。
- 点击表：完整字段、类型、非空性、默认值、字段说明、索引、约束。
- 点击关系：两端字段与基数、外键定义、删除/更新策略、关联规则。数据库外键与逻辑/嵌入关系明确区分，不虚构 FK、CASCADE 或不存在的表间关系。
- 完整字段与关系详情登记在 model/architecture.yaml 的实体/关系 `data_model` 中；生成宏投影图上摘要。已有稳定 entity/relation ID 沿用，不以图中排序或临时序号作为身份。点击后可复制定位信息。

## 表的登记示例

As-Is 的显式 SQL schema 先执行 [源码提取与绑定](../analysis/source-extraction.md)，
由绑定命令生成字段、索引与约束，保留 source_fact 引用；类型与约束变更在校验时对源检查。
ORM、动态迁移与非关系存储仍按实际证据建模，说明解析范围之外的部分。

在已有实体（保留 id/name/kind/evidence_refs 等）上增加：

```yaml
data_model:
  kind: table
  storage: table # table / collection / document / file / key-value / record
  completeness: complete
  gaps: []
  description: 已提交的业务订单
  fields:
    - {name: id, type: UUID, nullable: false, primary_key: true, description: 订单标识}
    - {name: customer_id, type: UUID, nullable: false, foreign_key: true, description: 下单客户}
    - {name: status, type: TEXT, nullable: false, key: true, default: pending, description: 订单状态}
    - {name: note, type: TEXT, nullable: true, description: 备注}
  indexes:
    - {name: orders_customer, fields: [customer_id], unique: false}
  constraints:
    - {name: status_values, definition: "CHECK (status IN ('pending', 'paid'))"}
```

`fields` 列出完整字段；PK/FK 与 `key: true` 字段才进入图上摘要。类型和说明来自已读证据。`nullable: unknown` 必须以 `completeness: partial` 加 gaps 说明；没查到索引不等于无索引。索引支持复合 fields 与表达式 definition。仅在确认没有额外索引/约束后使用空数组和 complete。默认值未确认可省略，不以 null 代替未知。

SQL 图中 `*` 对应已核实非空约束；不是 PK，渲染提示统一为【非空】。对象/文档图中说明必填的语义；默认生成 ID 不等于用户必须输入。完整性标记描述本次检查覆盖，不是运行保证。

## 关系的登记示例

在已有共享关系上增加以下内容；这里 from=orders、to=customers，from 是引用侧，to 是被引用侧：

```yaml
data_model:
  kind: relationship
  relationship_type: foreign-key # foreign-key / logical / embedded
  completeness: complete
  gaps: []
  from_fields: [customer_id]
  to_fields: [id]
  from_cardinality: zero-or-many
  to_cardinality: one
  foreign_key: FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE RESTRICT
  on_delete: RESTRICT
  on_update: NO ACTION
  rules: [每个订单必须关联一个客户；一个客户可有零到多个订单]
```

基数允许 one / zero-or-one / zero-or-many / one-or-many，分别描述 from/to 端实例数。复合外键按对应顺序登记字段。logical/embedded 的 foreign_key 必须为 null；删除策略按应用实际规则写，不适用时写“不适用”。未知策略写“未确认”并登记 partial/gaps，不推测数据库默认行为。

## 原生图源与验收

在 alias_map 注册表，在 relation_refs 注册关系。图源使用 `D_orders()`、`D_customers()` 和 `R_orders_customer()`，参见 [模板](../../assets/templates/plantuml/er.puml)。编译器从详情生成表摘要和 Crow’s Foot 连线，关系标签携带可点击定位。已有手写原生表结构仍可渲染；新建/重新分析的数据模型图应改用生成宏，避免详情与绘图字段重复维护。

验收时分别点击表和关系，核对完整详情与源证据，检查基数两端、必填符号和删除规则，验证非关键字段没有挤进图上摘要。对于非关系存储，展示真实记录结构、逻辑标识与引用；没有关联时不制造连线。人工核对数据语义与迁移的实际应用范围，机器 Schema 校验不能替代这一步。
