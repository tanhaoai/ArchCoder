"""Enhance native presentation views without replacing their symbols or geometry."""
import xml.etree.ElementTree as ET
from .common import is_c4
NS='http://www.w3.org/2000/svg'

def enhance(svg,view,model,tokens):
    if view['visual_strategy']!='presentation' or is_c4(view):return svg
    root=ET.fromstring(svg);entities={e['id']:e for e in model['entities']}
    dark=tokens['theme']=='technical-dark'
    roles={
      'service':('#12382F','#52C9A4') if dark else ('#E8F5EF','#359376'),
      'system':(tokens['focus_surface'],tokens['accent']),
      'store':(tokens['storage_surface'],tokens['storage_border']),
      'external':(tokens['external_surface'],tokens['border'])}
    for group in root.iter():
        alias=group.get('data-entity');eid=view['alias_map'].get(alias)
        if not eid or group.get('class')!='entity':continue
        entity=entities[eid];kind=entity['kind']
        role='store' if kind in {'store','database'} else 'external' if kind in {'external','person'} else 'system' if kind=='system' else 'service'
        fill,stroke=roles[role]
        shapes=[e for e in group if e.tag.split('}')[-1] in {'rect','path','ellipse','polygon'}]
        if not shapes:continue
        # Retain paths for cylinders, UML component glyphs and deployment artifacts.
        for shape in shapes:
            if shape.get('fill') not in {None,'none','transparent'}:
                shape.set('fill',fill)
            style=shape.get('style','')
            import re
            style=re.sub(r'stroke:#[0-9A-Fa-f]+',f'stroke:{stroke}',style)
            style=re.sub(r'stroke-width:[\d.]+', 'stroke-width:1.5',style)
            shape.set('style',style)
    return ET.tostring(root,encoding='unicode')
