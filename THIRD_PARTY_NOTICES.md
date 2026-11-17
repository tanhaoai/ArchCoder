# Third-party materials

This skill's compiler, schemas, templates and workflows were authored for this
project. Design references are acknowledged below; their templates/code are not
included or required at runtime.

| Reference | Authors | License | Reviewed Git blob |
|---|---|---|---|
| [architecture-diagram](https://github.com/cocoon-ai/architecture-diagram-generator) | Cocoon AI | MIT | 1d19a61ef259ae87944baa4147fcfa70b5ce982a |
| [architecture-diagrams](https://github.com/relux-works/skill-architecture-diagrams) | Relux Works | Apache-2.0 | e58a12207868686825c3528755e74c2a22179ef2 |
| [diagram-design](https://github.com/cathrynlavery/diagram-design) | Cathryn Lavery | MIT | 6eb03013afab77fb1d67b9f40d0880b95649b357 |

Reference source files, licenses and download provenance remain in the temporary
directory recorded by the repository's `reference-downloads.json`.

Bundled runtime resources:

- **C4-PlantUML**, copyright Ricardo Niepel and contributors, MIT. See
  [license](assets/vendor/c4/LICENSE) and [provenance](assets/vendor/provenance.json).
  Version in source: 2.15.0beta1; each upstream file has a recorded blob SHA.
  The only source adaptation rewrites remote fallback includes to local paths.
- **PlantUML 1.2025.2**, copyright Arnaud Roques and contributors, GPL-3.0-or-later.
  Invoked as a separate local process. See [license](assets/vendor/plantuml/LICENSE.txt).
  Corresponding source is the [v1.2025.2 tag](https://github.com/plantuml/plantuml/tree/v1.2025.2)
  and [source archive](https://github.com/plantuml/plantuml/archive/refs/tags/v1.2025.2.tar.gz).
  The binary was taken from a pre-existing local installation, not fetched from
  an unrecorded URL; its observed version and exact SHA256 are in the lock.

Java, Graphviz, Python dependencies, Chromium, librsvg and system fonts are used
from the host installation and are not redistributed. No system font files are
copied into generated architecture packages. Librsvg is used only by the explicit
diagnostic `--no-browser` option and does not count as Playwright validation.
