from __future__ import annotations

import html
import json
import math
import textwrap
import xml.etree.ElementTree as ET

from PIL import ImageFont

from .common import SKILL, inside, output, read_yaml, run
from .authoring import load_layout


def render(root, model, view, tokens):
    data = read_yaml(inside(root, view["source"]))
    entities = {e["id"]: e for e in model["entities"]}
    font_path = run(["fc-match", "-f", "%{file}", tokens["font"]])
    font = ImageFont.truetype(font_path, 17)
    nodes = {n["id"]: n for n in data["nodes"]}
    labels = {}
    dims = {}
    for n in nodes.values():
        # Explicit line wrapping is measured with the same local CJK family.
        name = entities[n["entity"]]["name"]
        lines = []
        for line in name.splitlines():
            lines.extend(textwrap.wrap(line, width=22, break_long_words=False) or [line])
        labels[n["id"]] = lines
        width = max(164, max(font.getlength(line) for line in lines) + 38)
        height = max(88, 30 + len(lines) * 23 + 22)
        if n["type"] == "process":
            width = height = max(150, width + 16, height + 32)
        dims[n["id"]] = (math.ceil(width / 4) * 4, math.ceil(height / 4) * 4)
    layout = data.get("layout", {})
    sidecar=load_layout(root,view)
    if sidecar:
        c=sidecar.get("constraints",{})
        layout={"rankdir":"TB" if c.get("direction")=="top-to-bottom" else "LR",**{k:c[k] for k in ("nodesep","ranksep") if k in c}}
    dot = ["digraph Blueprint {", f'graph [rankdir={layout.get("rankdir", "LR")}, nodesep={layout.get("nodesep", .65)}, ranksep={layout.get("ranksep", 1.2)}, splines=polyline, pad=.25, margin=.1, bgcolor="transparent", fontname={json.dumps(tokens["font"])}, fontsize=16];', 'node [label="", fixedsize=true];', f'edge [fontname={json.dumps(tokens["font"])}, fontsize=15, arrowsize=.8];']
    def declaration(n):
        w, h = dims[n["id"]]
        shape = "circle" if n["type"] == "process" else "box"
        return f'{n["id"]} [width={w/72}, height={h/72}, shape={shape}];'
    dot.extend(declaration(n) for n in nodes.values())
    for f in data["flows"]:
        label = f["data"]
        dot.append(f'{f["from"]} -> {f["to"]} [id="{f["id"]}", label={json.dumps(label, ensure_ascii=False)}];')
    dot.append("}")
    dot_path = output(root, f'generated/{view["id"]}.dot')
    dot_path.write_text("\n".join(dot), encoding="utf-8")
    graph = json.loads(run(["dot", "-Tjson", str(dot_path)], timeout=30))
    output(root, f'generated/{view["id"]}-layout.json').write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
    _, _, width, height = map(float, graph["bb"].split(","))
    ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", ns)
    svg = ET.Element(f"{{{ns}}}svg", {"viewBox": f"0 0 {width+32} {height+32}", "width": str(width+32), "height": str(height+32)})
    def element(tag, attrs, text=None, parent=svg):
        e = ET.SubElement(parent, f"{{{ns}}}{tag}", {k: str(v) for k, v in attrs.items()})
        e.text = text
        return e
    defs = element("defs", {})
    marker = element("marker", {"id": "flow_arrow", "viewBox": "0 0 10 10", "refX": 9, "refY": 5, "markerWidth": 7, "markerHeight": 7, "orient": "auto-start-reverse"}, parent=defs)
    element("path", {"d": "M 0 0 L 10 5 L 0 10 z", "fill": tokens["edge"]}, parent=marker)
    def point(p):
        return p[0]+16, height-p[1]+16
    def text(x, y, value, size=16, color=None, weight="normal", attrs=None):
        return element("text", {"x": x, "y": y, "text-anchor": "middle", "font-family": tokens["font"], "font-size": size, "font-weight": weight, "fill": color or tokens["text"], **(attrs or {})}, value)
    for obj in graph.get("objects", []):
        if obj["name"].startswith("cluster_"):
            x0,y0,x1,y1=map(float,obj["bb"].split(","))
            element("rect", {"x": x0+16,"y":height-y1+16,"width":x1-x0,"height":y1-y0,"fill":tokens['zone_surface'],"stroke":tokens["security"],"stroke-dasharray":"7 5","rx":6})
            text((x0+x1)/2+16,height-y1+38,obj.get("label",obj["name"]),15,tokens["security"],"bold")
    flows = {f["id"]: f for f in data["flows"]}
    pending_labels=[]
    for edge in graph.get("edges", []):
        f=flows[edge["id"]]
        group=element("g", {"data-flow": f["id"], "data-from": f["from"], "data-to": f["to"]})
        for draw in edge.get("_draw_", []):
            if draw["op"] == "b":
                pts=[point(p) for p in draw["points"]]
                path=f"M {pts[0][0]},{pts[0][1]} "
                for i in range(1,len(pts),3):
                    path+="C "+" ".join(f"{x},{y}" for x,y in pts[i:i+3])+" "
                element("path", {"d":path,"fill":"none","stroke":tokens["edge"],"stroke-width":1.7,"marker-end":"url(#flow_arrow)","data-edge":f["id"]},parent=group)
        if "lp" in edge:
            lx,ly=point(tuple(map(float,edge["lp"].split(","))))
            lines=edge["label"].replace('\\n','\n').split("\n")
            label_width=max(font.getlength(line) for line in lines)+20
            pending_labels.append((f['id'],lx,ly,lines,label_width))
    for obj in graph.get("objects", []):
        if obj["name"] not in nodes:
            continue
        n=nodes[obj["name"]]; x,y=point(tuple(map(float,obj["pos"].split(","))))
        w,h=dims[n["id"]]
        group=element("g", {"data-node":n["id"],"data-entity":n["entity"]})
        attrs={"fill":tokens['focus_surface'] if n['type']=='process' else tokens["surface"],"stroke":tokens["accent"] if n["type"]=="process" else tokens["border"],"stroke-width":1.8}
        if n["type"]=="process":
            element("circle",{"cx":x,"cy":y,"r":w/2,**attrs},parent=group)
        elif n["type"]=="store" and view["kind"]=="data-flow":
            element("rect",{"x":x-w/2,"y":y-h/2,"width":w,"height":h,"fill":tokens['storage_surface'],"data-bounds":"true"},parent=group)
            for sy in (y-h/2,y+h/2):
                element("line",{"x1":x-w/2,"x2":x+w/2,"y1":sy,"y2":sy,"stroke":tokens["border"],"stroke-width":2},parent=group)
        else:
            element("rect",{"x":x-w/2,"y":y-h/2,"width":w,"height":h,**attrs},parent=group)
        lines=labels[n["id"]]
        start=y-(len(lines)-1)*11-6
        for i,line in enumerate(lines):
            item=text(x,start+i*23,line,17,weight="bold",attrs={"data-node-label":n["id"]})
            svg.remove(item);group.append(item)
        item=text(x,start+len(lines)*23,n["type"]+" · "+n["id"],12,tokens["muted_text"])
        svg.remove(item);group.append(item)
    # Transparent label hit areas preserve connector visibility and clickable identity.
    for flow_id,x,y,lines,w in pending_labels:
        h=len(lines)*20+10
        group=element('g',{'data-flow-label':flow_id})
        element("rect",{"x":x-w/2,"y":y-h/2,"width":w,"height":h,"fill":"none","pointer-events":"all","data-edge-label":"true"},parent=group)
        for i,line in enumerate(lines):
            item=text(x,y-(len(lines)-1)*10+5+i*20,line,13,tokens["muted_text"])
            svg.remove(item);group.append(item)
    return ET.tostring(svg,encoding="unicode")
