from __future__ import annotations

import os
import re
import shutil
import tempfile

from .common import SKILL, inside, output, run, is_c4
from .registry import compile_registry
from .styles import compile_theme
from .authoring import layout_puml
from .notation import annotate_source
from . import reader_legend


def render(root, model, view, tokens):
    source = inside(root, view["source"]).read_text(encoding="utf-8")
    source = annotate_source(source, view["kind"]) if not is_c4(view) else source
    registry = compile_registry(root, model, view)
    theme = compile_theme(root, tokens, is_c4(view), view['kind'])
    # Isolated cwd + JVM allowlist + restricted authored dialect. No network renderer.
    with tempfile.TemporaryDirectory(prefix="bp-render-", dir=output(root, "generated/work").parent) as work:
        from pathlib import Path
        work = Path(work)
        (work / "registry.puml").write_text(annotate_source(registry.read_text(), view["kind"]) if not is_c4(view) else registry.read_text(), encoding="utf-8")
        shutil.copy2(theme, work / "theme.puml")
        includes = ""
        if is_c4(view):
            shutil.copytree(SKILL / "assets/vendor/c4", work / "c4")
            entry = {'landscape':'C4_Context.puml','context':'C4_Context.puml','container':'C4_Container.puml',
                     'deployment':'C4_Deployment.puml','component':'C4_Component.puml'}[view['kind']]
            includes += '!define RELATIVE_INCLUDE\n!include c4/' + entry + '\n'
            if view['kind']=='deployment':
                includes += '!include c4/C4_Component.puml\n'
        includes += "!include theme.puml\n!include registry.puml\n"
        if is_c4(view):
            # PlantUML keeps only the last legend. Merge native notation into an
            # authored legend so scope/omission/arrow explanations survive export.
            authored = list(re.finditer(r"(?ms)^[ \t]*legend\b[^\n]*\n.*?^[ \t]*endlegend\b", source))
            if len(authored) > 1:
                raise ValueError("C4 views support one combined authored legend")
            if authored:
                source = re.sub(r"(?m)^([ \t]*)endlegend\b", '$getLegendTable(Small())\n\\1endlegend', source, count=1)
                source = re.sub(r"(?m)^([ \t]*legend\b)", '$getHideStereotype("true")\n\\1', source, count=1)
            else:
                source = source.replace('@enduml', 'SHOW_LEGEND()\n@enduml')
        compiled = source.replace("@startuml", "@startuml\n" + includes + layout_puml(root,view), 1)
        output(root,f"generated/compiled/{view['id']}.{tokens['theme']}.puml").write_text(compiled)
        (work / "diagram.puml").write_text(compiled, encoding="utf-8")
        env = dict(os.environ, PLANTUML_SECURITY_PROFILE="ALLOWLIST", GRAPHVIZ_DOT=shutil.which("dot") or "dot")
        argv=["java", "-Xmx512m", "-Djava.awt.headless=true", "-DPLANTUML_SECURITY_PROFILE=ALLOWLIST", f"-Dplantuml.allowlist.path={work}", "-jar", str(SKILL / "assets/vendor/plantuml/plantuml.jar"), "-charset", "UTF-8", "-tsvg", "-nometadata", "diagram.puml"]
        try:
            run(argv, cwd=work, env=env, timeout=60)
        except ValueError:
            if (work/"diagram.svg").exists():
                shutil.copy2(work/"diagram.svg",output(root,f'validation/{view["id"]}-render-error.svg'))
            shutil.copy2(work/"diagram.puml",output(root,f'generated/{view["id"]}-failed.puml'))
            raise
        svg = (work / "diagram.svg").read_text(encoding="utf-8")
        if "Syntax Error" in svg or "An error has" in svg:
            raise ValueError("PlantUML returned an error diagram")
        reader_source = reader_legend.without_legend(compiled)
        reader_svg = svg
        if reader_source != compiled:
            (work / "diagram.puml").write_text(reader_source, encoding="utf-8")
            run(argv, cwd=work, env=env, timeout=60)
            reader_svg = (work / "diagram.svg").read_text(encoding="utf-8")
            if "Syntax Error" in reader_svg or "An error has" in reader_svg:
                raise ValueError("PlantUML returned an error in the reader diagram")
        output(root, f'generated/reader/{view["id"]}.{tokens["theme"]}.svg').write_text(
            reader_legend.attach(svg, reader_svg, view['kind']), encoding='utf-8')
        return svg
