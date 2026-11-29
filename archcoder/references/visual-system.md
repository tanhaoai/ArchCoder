# Visual system v3

Semantics > relationship completeness > consistency > readability > aesthetics.

C4 views use the concise native notation in [C4 conventions](c4-conventions.md).
Context/landscape/container are presentation views within that grammar; deployment and UML component
use presentation styling with exact containment/interfaces (4/5). DFD uses moderate
notation-preserving enhancement (3/5). Dynamic/sequence/activity/state use restrained native
notation (2/5). ER/class retain strict cardinality and type relations (1/5).
Lower freedom means precision through spacing and alignment, never rough output.

Default editorial-light; technical-dark is rendered separately from native sources.
HTML switches between the two SVGs, without color filters or changed topology.
Use common typography, title structure and role colors. All extra markers need a
legend; color alone must not communicate facts. Keep meaningful text readable at
100% and allow scroll/zoom on small screens. Split dense views instead of shrinking labels. Document view-specific omissions while
preserving relationships in the shared model. Check every actual render for clipping, collisions,
missing labels, wrong arrow directions and intact start/end/fork/join symbols.

For non-C4 presentation views, use a subtle dot grid, cyan system boundaries, emerald
application/component surfaces, violet storage and slate external systems. Preserve
native UML shapes and all edge geometry; a card stripe is decorative, not a new
semantic mark. Avoid glow, pulsing or tiny labels. Details slide in from the right over the canvas on desktop and mobile. Keep the canvas
width and current viewport stable when opening and closing details. Strict views use the same typography and spacing with
restrained surfaces and crisp, higher-contrast lines; they receive no card decoration.

Choose orientation by readability and cross-view continuity. Store direction/separation in layout.yaml;
keep semantic containment in the professional source. Titles use project short name,
kind and description_name consistently. Omit duplicate homepage browse cards.
