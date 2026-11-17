# Container view

Scope: applications and data stores inside one software system. Show their responsibilities,
major technology choices and communication. Draw a named `System_Boundary`; repeat related
people/external systems for continuity with the context view. Each container has a name,
type, technology and short responsibility; each relevant edge has intent and protocol.

A container is an isolated runnable application or a data store, not a machine, Docker
instance or library. Separate browser-executed SPA from the static-content directory
that loads it. Servers, gateways, clusters, replicas and environment topology belong in
[deployment](deployment.md). Hosting in the same cloud does not establish ownership:
an external service API can be a software system, while an owned schema/bucket is an
internal container. A database schema and its database server are different elements.

## Microservices and groups

Within one system/team boundary, a microservice can group one or more containers.
An API and its schema are two containers, not components inside one “Java + MySQL”
container. An independently owned service can instead be a software system with its
own context/container views. Keep external service internals opaque to consumers.
An internal monolith-to-services change need not change an unchanged system context.

## Queues and topics

Model each relevant queue/topic as a data-store container. Broker/cluster placement is
a deployment concern. Name message/event types and expose producer-consumer coupling.
For simple point-to-point communication, the queue may be folded into a labeled edge;
record that omission. In pub/sub views, “publishes to” and “subscribes to” arrows can both
point to the topic: label actions rather than pretending all arrows are data flow.
Determine cross-system queue ownership before placing its boundary.

Native C4 supports `System_Boundary`, `Person`, `System_Ext`, `Container`, `ContainerDb`,
`ContainerQueue`, `Rel`. Use [template](../../assets/templates/plantuml/container.puml)
and the [shared rules](../c4-conventions.md). Check actual technology feasibility and
boundary ownership, not just whether the source renders.
