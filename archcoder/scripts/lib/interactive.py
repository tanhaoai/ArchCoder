"""Stable-ID navigation; SVG geometry and professional notation remain native."""
from __future__ import annotations
import json
import html
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from .common import SKILL, inside, output, write_json
from .reader_legend import entries as legend_entries

from .view_directory import manifest_directory


def annotate(svg, view):
    tree=ET.fromstring(svg)
    parents={child:parent for parent in tree.iter() for child in parent}
    aliases=view['alias_map']
    for node in tree.iter():
        alias=node.get('data-node') or node.get('data-entity')
        if not alias:
            ident=node.get('id','')
            alias=ident.removeprefix(view['id']+'-')
        entity=aliases.get(alias)
        trusted_anchor=False
        local = next((e['id'] for e in view.get('elements', []) if e.get('alias') == alias), None)
        if local:
            node.set('data-ref-key', 'local:'+view['id'].removesuffix('__dark')+':'+local)
        if node.get('data-edge') or node.get('data-flow-label'):
            edge = node.get('data-edge') or node.get('data-flow-label')
            if any(e['id'] == edge for e in view.get('elements', [])):
                node.set('data-ref-key', 'local:'+view['id'].removesuffix('__dark')+':'+edge)
        for key in ('href','{http://www.w3.org/1999/xlink}href'):
            href=node.get(key,'')
            if href.startswith('#entity_'):
                trusted_anchor=True
                entity=aliases.get(href[len('#entity_'):]);node.attrib.pop(key)
            elif href.startswith('#ac_'):
                trusted_anchor=True
                node.set('data-ref-key','local:'+view['id'].removesuffix('__dark')+':'+href[4:]);node.attrib.pop(key)
            elif href.startswith('#relation_'):
                trusted_anchor=True
                target=node
                if view['kind']=='er':
                    parent=parents.get(node)
                    while parent is not None:
                        if 'link' in parent.get('class','').split():
                            target=parent;break
                        parent=parents.get(parent)
                target.set('data-ref-key','relation:'+href[len('#relation_'):])
                target.set('tabindex','0');target.set('role','button')
                target.set('aria-label','查看关系 '+href[len('#relation_'):])
                node.attrib.pop(key)
        if trusted_anchor:
            for child in node.iter():
                if child.get('text-decoration')=='underline':child.attrib.pop('text-decoration')
        if entity:
            node.set('data-entity-id',entity);node.set('tabindex','0')
            node.set('data-occurrence-id', alias or '')
            node.set('data-ref-key','entity:'+entity)
            node.set('role','button');node.set('aria-label','查看实体 '+entity)
    return ET.tostring(tree,encoding='unicode')

def for_page(svg):
    tree=ET.fromstring(svg)
    x,y,w,h=map(float,tree.get('viewBox').split())
    # The HTML heading owns the title; exported SVG retains its full title/footer.
    top=float(tree.get('data-content-top','100'))
    tree.set('viewBox',f'0 {top} {w} {h-top-54}')
    tree.set('height',str(h-top-54))
    for node in list(tree):
        if node.tag.split('}')[-1]=='text':tree.remove(node)
    return ET.tostring(tree,encoding='unicode')

def publish(root,model,manifest,build,tokens):
    env=Environment(loader=FileSystemLoader(SKILL/'assets/templates/html'),autoescape=True)
    table={v['id']:v for v in manifest['views']}
    navigation=list(table.values())
    catalog={e['id']:{**e,'views':[v['id'] for v in table.values() if e['id'] in v['entity_refs']]} for e in model['entities']}
    directory=manifest.get('directory') or manifest_directory(model, manifest)
    payload={'entities':catalog,'views':table,'home':manifest['home'],'entry':manifest['entry_entity'],'relations':model['relations'],'evidence':model.get('evidence',[]),'requirements':model.get('requirements',[]),'navigation_groups':directory['groups'], 'structural_name_sets':directory['name_sets'], 'drill_targets':directory['drill_targets'], 'decomposition_scope':directory['decomposition_scope'], 'decomposition_gaps':directory['decomposition_gaps']}
    if 'partial' in directory['decomposition_scope']:
        # Show the declared slice and ownership gaps in the existing scope panel.
        notes = ['局部结构范围 · ' + directory['decomposition_scope']['partial'], *directory['decomposition_gaps']]
        model = {**model, 'limitations': [*model.get('limitations', []), *notes]}
    workflow_path=Path(root)/'archcoder-context.json'
    if workflow_path.exists():
        payload['workflow']=json.loads(workflow_path.read_text())
        # Membership hashes are publication evidence, never reader interaction data.
        # Retain them in the baseline/context, rather than multiplying by every page.
        for base in [payload['workflow']['current'],*payload['workflow'].get('opposite_versions',[])]:
            base.pop('source_inventory',None)
            base.pop('directory',None)
            graph_report=base.pop('langgraphs',{})
            if graph_report.get('diagnostics'):
                base['langgraph_diagnostics']=graph_report['diagnostics']
            for gap in base.get('analysis',{}).get('gaps',[]):
                if 'paths' in gap:
                    gap['path_count']=len(gap.pop('paths'))
    write_json(output(root,'manifest.json'),{'schema_version':'3.1',**payload,'view_plan':manifest['view_plan']})
    js=(SKILL/'assets/templates/html/source-code.js').read_text()+'\n'+(SKILL/'assets/templates/html/navigation.js').read_text()+'\n'+(SKILL/'assets/templates/html/review.js').read_text()
    css=(SKILL/'assets/templates/html/navigation.css').read_text()+'\n'+(SKILL/'assets/templates/html/review.css').read_text()+'\n'+(SKILL/'assets/templates/html/source-code.css').read_text()
    for v in table.values():
        page_title=v['title']
        page_entities=v['entity_refs']
        path=inside(root,f'rendered/{v["id"]}.svg')
        if not path.exists():continue
        reader=inside(root,f'rendered/{v["id"]}.reader.svg')
        svg=for_page((reader if reader.exists() else path).read_text())
        legend=legend_entries(svg)
        # C4 uses a box glyph as a swatch; the reader supplies its own color dot.
        for item in legend:
            if item.get('color') and item['text'].startswith('▯ '):item['text']=item['text'][2:]
        # PlantUML turns a leading * into a vector bullet; retain its literal
        # meaning in authored notation explanations when converting to HTML.
        authored=inside(root,v['source']).read_text()
        graph=json.loads(authored) if v['kind']=='langgraph' else None
        for block in re.findall(r'(?ms)^\s*legend\b[^\n]*\n(.*?)^\s*endlegend\b',authored):
            for line in block.splitlines():
                if line.strip().startswith('* '):
                    suffix=line.strip()[2:]
                    local_labels={e['id']:e['label'] for e in v.get('elements',[])}
                    suffix=re.sub(r'\$L_([a-z][a-z0-9_]*)',lambda m:local_labels.get(m[1],m[0]),suffix)
                    for item in legend:
                        if item['text']==suffix:item['text']='* '+suffix
            for ident in re.findall(r'\$L_([a-z][a-z0-9_]*)',block):
                label=next((e['label'] for e in v.get('elements',[]) if e['id']==ident),None)
                if label:
                    for item in legend:
                        if ' '.join(label.split()) in ' '.join(item['text'].split()):
                            item.setdefault('refs',[]).append({'key':'local:'+v['id']+':'+ident,'label':label})
        dark_path=inside(root,f'rendered/{v["id"]}.dark.svg')
        dark_reader=inside(root,f'rendered/{v["id"]}.reader.dark.svg')
        dark_svg=for_page((dark_reader if dark_reader.exists() else dark_path).read_text()) if dark_path.exists() else svg
        home=v['id']==manifest['home']
        prefix='' if home else '../'
        crumbs=[];parent=v.get('parent_view')
        while parent:
            crumbs.insert(0,table[parent]);parent=table[parent].get('parent_view')
        alternative_ids = dict.fromkeys(vid for g in directory['groups'] for row in g['entries']
                                        if v['id'] in row.get('targets', []) for vid in row['targets']
                                        if vid != v['id'])
        alternatives = [table[vid] for vid in alternative_ids]
        page=env.get_template('interactive.html.j2').render(alternatives=alternatives,model=model,view=v,graph=graph,svg=svg,dark_svg=dark_svg,css=css,js=js,payload=payload,home=home,prefix=prefix,navigation_groups=payload['navigation_groups'],views=navigation,crumbs=crumbs,page_title=page_title,page_entities=page_entities,legend=legend)
        output(root,'index.html' if home else f'views/{v["id"]}.html').write_text(page)
    return payload
