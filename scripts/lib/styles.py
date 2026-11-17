from __future__ import annotations

import re
from .common import SKILL, output, read_yaml


def load_tokens(root, theme=None):
    path = root / "styles/tokens.yaml"
    tokens = read_yaml(SKILL / f"assets/themes/{theme or 'editorial-light'}.yaml") if theme or not path.exists() else read_yaml(path)
    required = {"canvas", "surface", "text", "muted_text", "border", "edge", "accent", "security", "font", "theme"}
    if not required <= tokens.keys():
        raise ValueError(f"Theme missing: {required - tokens.keys()}")
    if tokens['theme'] not in {'editorial-light','technical-dark'}:
        raise ValueError('Unknown theme')
    tokens={**read_yaml(SKILL/f"assets/themes/{tokens['theme']}.yaml"),**tokens}
    for key in ('canvas','surface','text','muted_text','border','edge','accent','security','focus_surface','zone_surface','storage_surface','storage_border','external_surface'):
        if not re.fullmatch(r'#[A-Fa-f0-9]{6}',str(tokens[key])):raise ValueError(f'Invalid color token: {key}')
    for key in ('font','mono_font'):
        if key in tokens and not re.fullmatch(r'[\w .-]+',tokens[key]):raise ValueError(f'Invalid font token: {key}')
    return tokens


def compile_theme(root, t, c4=False, kind=None):
    if c4:
        return compile_c4_theme(root, t, kind)
    # <style> covers native elements; C4 uses its explicit adapter below.
    text = f'''skinparam backgroundColor {t['canvas']}
skinparam defaultFontName {t['font']}
skinparam defaultFontSize 16
skinparam shadowing false
skinparam roundcorner 10
skinparam nodesep 48
skinparam ranksep 68
skinparam ArrowColor {t['edge']}
skinparam ArrowFontColor {t['muted_text']}
skinparam ArrowFontSize 12
skinparam sequenceMessageAlign center
skinparam sequenceParticipantPadding 24
skinparam sequenceBoxPadding 16
skinparam ParticipantPadding 24
skinparam sequenceArrowThickness 1.4
skinparam ArrowThickness 1.4
skinparam classAttributeIconSize 0
skinparam packageStyle rectangle
hide empty members
<style>
root {{
  FontName {t['font']}
  FontSize 16
  FontColor {t['text']}
  LineColor {t['border']}
  BackGroundColor {t['surface']}
  Padding 18
  LineThickness 1.3
}}
title {{ FontSize 28; FontColor {t['text']} }}
note {{ FontSize 14; BackGroundColor {t['surface']}; LineColor {t['border']} }}
arrow {{ FontSize 12; FontColor {t['muted_text']}; LineColor {t['edge']} }}
document {{ BackGroundColor {t['canvas']} }}
activityDiagram {{
  circle {{ BackGroundColor {t['text']}; LineColor {t['text']} }}
  activityBar {{ BackGroundColor {t['text']}; LineColor {t['text']} }}
}}
stateDiagram {{
  circle {{ BackGroundColor {t['text']}; LineColor {t['text']} }}
}}
</style>
'''
    # Compatibility adapter for the pinned native renderers (sequence/IE/state).
    for shape in ("component", "class", "state", "activity", "entity", "participant", "database", "node", "rectangle", "package"):
        text += f"skinparam {shape}BackgroundColor {t['surface']}\nskinparam {shape}BorderColor {t['border']}\nskinparam {shape}FontColor {t['text']}\n"
    if kind in {'component','deployment'}:
        # Presentation views use role color and zone hierarchy inside the native diagram.
        text += f'''<style>
package {{ BackGroundColor {t['zone_surface']}; FontSize 18 }}
node {{ BackGroundColor {t['zone_surface']}; FontSize 18 }}
artifact {{ BackGroundColor {t['focus_surface']}; LineColor {t['accent']} }}
database {{ BackGroundColor {t['storage_surface']}; LineColor {t['storage_border']} }}
folder {{ BackGroundColor {t['storage_surface']}; LineColor {t['storage_border']} }}
.orchestrator {{ BackGroundColor {t['focus_surface']}; LineColor {t['accent']}; LineThickness 1.5 }}
.storage {{ BackGroundColor {t['storage_surface']}; LineColor {t['storage_border']} }}
.external {{ BackGroundColor {t['external_surface']}; LineColor {t['border']} }}
</style>
'''
    if kind in {'component','deployment','container','context'}:
        text += f"skinparam nodesep 56\nskinparam ranksep 80\n"
        text += f"<style>\ncomponent {{ FontStyle bold; LineThickness 1.6 }}\nnode {{ LineThickness 1.6 }}\n</style>\n"
    dest = output(root, f"generated/theme-{kind or 'native'}.puml")
    dest.write_text(text, encoding="utf-8")
    return dest


def compile_c4_theme(root, t, kind):
    """Keep native C4 shape/text grammar; no generic UML or SVG card overrides."""
    dark = t['theme'] == 'technical-dark'
    canvas = '#0B1220' if dark else '#FFFFFF'
    ink = '#E5E7EB' if dark else '#333333'
    external = '#5B6472' if dark else '#777777'
    text = f"""skinparam backgroundColor {canvas}
skinparam defaultFontName {t['font']}
skinparam defaultFontSize 14
skinparam shadowing false
skinparam roundcorner 0
skinparam packageTitleAlignment left
skinparam nodesep 50
skinparam ranksep 70
skinparam ArrowThickness 1.2
skinparam ArrowFontSize 12
skinparam legendFontColor {ink}
skinparam legendBackgroundColor {canvas}
!$ARROW_FONT_SIZE = 11
!$TECHN_FONT_SIZE = 12
!$ELEMENT_FONT_SIZE = 14
<style>
rectangle {{ HorizontalAlignment center }}
.node {{ HorizontalAlignment left; MinimumWidth 480 }}
.boundary {{ HorizontalAlignment left }}
</style>
SHOW_ELEMENT_TYPE($hidePersonType=false)
SHOW_PERSON_OUTLINE()
UpdateElementStyle("person", $legendText="Person", $bgColor="#08427B", $fontColor="#FFFFFF", $borderColor="#08427B")
UpdateElementStyle("system", $legendText="Software System", $bgColor="#1168BD", $fontColor="#FFFFFF", $borderColor="#1168BD")
UpdateElementStyle("container", $legendText="Container", $bgColor="#2879BE", $fontColor="#FFFFFF", $borderColor="#2879BE")
UpdateElementStyle("component", $legendText="Component", $bgColor="#85BBF0", $fontColor="#102A43", $borderColor="#78A8D8")
UpdateElementStyle("node", $legendText="Deployment Node", $bgColor="{canvas}", $fontColor="{ink}", $borderColor="{t['border']}")
UpdateRelStyle($textColor="{ink}", $lineColor="{ink}")
UpdateBoundaryStyle("", $bgColor="transparent", $fontColor="{ink}", $borderColor="{ink}")
UpdateBoundaryStyle("system", $bgColor="transparent", $fontColor="{ink}", $borderColor="{ink}")
UpdateBoundaryStyle("container", $bgColor="transparent", $fontColor="{ink}", $borderColor="{ink}")
!$LEGEND_TITLE_COLOR = "{ink}"
!$LEGEND_BG_COLOR = "{canvas}"
!$LEGEND_BORDER_COLOR = "{t['border']}"
"""
    for element in ('external_person', 'external_system', 'external_container', 'external_component'):
        text += f'UpdateElementStyle("{element}", $bgColor="{external}", $fontColor="#FFFFFF", $borderColor="{external}", $legendText="External {element.removeprefix('external_').title()}")\n'
    text += 'AddElementTag("storage", $bgColor="#2879BE", $fontColor="#FFFFFF", $borderColor="#2879BE", $legendText="Data store")\n'
    dest = output(root, f"generated/theme-{kind}.puml")
    dest.write_text(text, encoding='utf-8')
    return dest
