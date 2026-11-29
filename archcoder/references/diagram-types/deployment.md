# Deployment view

Name each view for its environment, site or infrastructure topology, for example
本地开发拓扑 or 生产集群拓扑. Use the description for start-up steps and individual hosts.


Scope: normally one software system in one named environment. Development, test, staging
and production have separate views when their topology differs. Widen to multiple systems
only when shared infrastructure is the question. Identify the environment in scope/title.

Place software system/container instances inside deployment nodes: devices, physical or
virtual hosts, Docker containers, application servers, JVMs or database servers. Nest nodes
to express real hosting. Infrastructure nodes such as DNS, routers and load balancers are
services used by the environment, distinct from nodes hosting application instances.

Preserve logical IDs from the [container](container.md) view. Use distinct aliases for
instances of the same container, or registered `instance_of` entities when needed. Keep
logical ownership separate from physical location. Embedded components remain inside their
application; never invent independent runtime services for libraries.

Show actual client execution location, mock/compatible development dependencies, external
system environment instances and environment-specific protocols. Include regions/zones,
subnets, network boundaries and private links only when relevant. State omissions such as
registries or unshown zones; unknown placement/replicas stay unknown. Deployment claims
require configuration/implementation evidence or explicit target assumptions.

Use `kind: deployment`, `notation: C4 Deployment`; native UML Deployment is also supported.
C4 uses `Deployment_Node`, `Container`, `ContainerDb`, `ContainerQueue`, `System_Ext` and
labeled relationships. The compiler also provides component macros for embedded code when
needed. Native UML can use node/device/artifact/database/folder. Label infrastructure types
explicitly when the notation has no dedicated macro. Choose vertical or horizontal layout
for readability and continuity, not as a correctness condition.

Maintain this view's own source/layout; a deployment diagram maps instances and does not
replace the logical container diagram. [C4 template](../../assets/templates/plantuml/deployment.puml)
or [UML template](../../assets/templates/plantuml/deployment-uml.puml).
