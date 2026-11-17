# Bundled third-party software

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
