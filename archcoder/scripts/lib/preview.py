from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import sync_playwright

from .common import SKILL, output, write_json, run, is_c4
from PIL import ImageFont

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)


def decorate(svg, view, tokens):
    original=ET.fromstring(svg)
    # Internal entity anchors must retain contrast in both native themes.
    for anchor in original.iter():
        if anchor.tag.split('}')[-1]=='a':
            for label in anchor.iter():
                if label.tag.split('}')[-1]=='text':label.set('fill',tokens['accent'])
    coords=list(map(float,original.get("viewBox", "0 0 0 0").split()))
    x,y,w,h=coords
    if not w or not h or max(w,h)>16000:
        raise ValueError("Invalid or excessive SVG dimensions")
    # Prefix native IDs and their references, preserving all native semantic geometry.
    ids={e.get("id"):view["id"]+"-"+e.get("id") for e in original.iter() if e.get("id")}
    for e in original.iter():
        if e.get("id"):
            e.set("id",ids[e.get("id")])
        for key,value in list(e.attrib.items()):
            for old,new in ids.items():
                value=value.replace("url(#"+old+")","url(#"+new+")")
                if value=="#"+old:value="#"+new
            e.set(key,value)
    width=max(800,w+64)
    font=ImageFont.truetype(run(['fc-match','-f','%{file}',tokens['font']]),28)
    title_lines=['']
    for char in view['title']:
        if font.getlength(title_lines[-1]+char)>width-96 and title_lines[-1]:title_lines.append('')
        title_lines[-1]+=char
    extra=(len(title_lines)-1)*36
    content_top=100+extra
    height=h+174+extra
    root=ET.Element(f"{{{NS}}}svg",{"viewBox":f"0 0 {width} {height}","width":str(width),"height":str(height),"role":"img","aria-labelledby":view["id"]+"-title "+view["id"]+"-desc","data-content-top":str(content_top),"data-kind":view["kind"],"data-mode":view["mode"],"data-visual-strategy":view['visual_strategy']})
    ET.SubElement(root,f"{{{NS}}}title",{"id":view["id"]+"-title"}).text=view["title"]
    ET.SubElement(root,f"{{{NS}}}desc",{"id":view["id"]+"-desc"}).text=view.get("description") or view["scope"]
    ET.SubElement(root,f"{{{NS}}}rect",{"width":str(width),"height":str(height),"fill":(("#0B1220" if tokens["theme"]=="technical-dark" else "#FFFFFF") if is_c4(view) else tokens["canvas"])})
    if view['visual_strategy']=='presentation' and not is_c4(view):
        defs=ET.SubElement(root,f"{{{NS}}}defs")
        pattern=ET.SubElement(defs,f"{{{NS}}}pattern",{'id':view['id']+'-grid','width':'28','height':'28','patternUnits':'userSpaceOnUse'})
        ET.SubElement(pattern,f"{{{NS}}}circle",{'cx':'1','cy':'1','r':'.65','fill':tokens['border'],'opacity':'.35'})
        ET.SubElement(root,f"{{{NS}}}rect",{'y':str(content_top),'width':str(width),'height':str(h+20),'fill':'url(#'+view['id']+'-grid)'})
        ET.SubElement(root,f"{{{NS}}}rect",{'x':'32','y':'22','width':'4','height':'58','rx':'2','fill':tokens['accent']})
    def text(tx,ty,value,size,color):
        ET.SubElement(root,f"{{{NS}}}text",{"x":str(tx),"y":str(ty),"font-family":tokens["font"],"font-size":str(size),"fill":color}).text=value
    text(48,40,view["kind"].upper()+" / "+view["mode"],13,tokens["accent"])
    for i,line in enumerate(title_lines):text(48,79+i*36,line,28,tokens["text"])
    group=ET.SubElement(root,f"{{{NS}}}g",{"transform":f"translate({(width-w)/2-x} {108+extra-y})"})
    group.extend(list(original))
    if view['visual_strategy']=='presentation' and not is_c4(view):
        role_colors=[tokens['accent'], '#52C9A4' if tokens['theme']=='technical-dark' else '#359376', tokens['storage_border'],tokens['border']]
        for i,(label,color) in enumerate(zip(['System','Application / Component','Store','External'],role_colors)):
            dx=32+i*185
            ET.SubElement(root,f"{{{NS}}}circle",{'cx':str(dx+4),'cy':str(height-45),'r':'3.5','fill':color})
            text(dx+16,height-41,label,12,tokens['muted_text'])
    text(32,height-16,"ArchCoder  ·  "+tokens["theme"]+"  ·  "+view["notation"],12,tokens["muted_text"])
    return ET.tostring(root,encoding="unicode")


def write_page(root, model, view, svg, tokens):
    env=Environment(loader=FileSystemLoader(SKILL/"assets/templates/html"),autoescape=select_autoescape())
    page=env.get_template("diagram.html.j2").render(model=model,view=view,svg=svg,tokens=tokens)
    path=output(root,f'generated/previews/{view["id"]}.html');path.write_text(page,encoding="utf-8")
    return path


def browser_capture(root, view, page_path, tokens):
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=2)
        requested=[]
        def block(route):
            if not route.request.url.startswith(("file:","data:","about:")):
                requested.append(route.request.url)
                route.abort()
            else:route.continue_()
        page.route("**/*",block)
        page.goto(page_path.as_uri(),wait_until="load")
        page.evaluate("document.fonts.ready")
        info=page.evaluate('''() => {
          const svg=document.querySelector('svg');const bounds=svg.getBoundingClientRect();
          const outside=[];const tiny=[];const overlaps=[];
          for(const t of svg.querySelectorAll('text')){
            if(!t.textContent.trim())continue;
            const b=t.getBoundingClientRect();
            if(b.left<bounds.left-1 || b.top<bounds.top-1 || b.right>bounds.right+1 || b.bottom>bounds.bottom+1)outside.push(t.textContent);
            if(parseFloat(getComputedStyle(t).fontSize)<12)tiny.push(t.textContent);
          }
          const nodes=[...svg.querySelectorAll('[data-node]')];
          const hit=(a,b)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>2 && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2;
          for(let i=0;i<nodes.length;i++)for(let j=i+1;j<nodes.length;j++)if(hit(nodes[i].getBoundingClientRect(),nodes[j].getBoundingClientRect()))overlaps.push([nodes[i].dataset.node,nodes[j].dataset.node]);
          for(const l of svg.querySelectorAll('[data-edge-label]'))for(const n of nodes)if(hit(l.getBoundingClientRect(),n.getBoundingClientRect()))overlaps.push(['edge label',n.dataset.node]);
          const transit=[];
          for(const path of svg.querySelectorAll('[data-edge]')){
            const flow=path.closest('[data-flow]');const matrix=path.getScreenCTM();
            for(const n of nodes){if(n.dataset.node===flow.dataset.from || n.dataset.node===flow.dataset.to)continue;
              const b=n.getBoundingClientRect();
              for(let i=1;i<80;i++){const pt=path.getPointAtLength(path.getTotalLength()*i/80);const screen=new DOMPoint(pt.x,pt.y).matrixTransform(matrix);
                if(screen.x>b.left+2 && screen.x<b.right-2 && screen.y>b.top+2 && screen.y<b.bottom-2){transit.push([path.dataset.edge,n.dataset.node]);break;}}
            }
          }
          return {outside,tiny,overlaps,transit,width:bounds.width,height:bounds.height,font:getComputedStyle(svg.querySelector('text')).fontFamily,fontLoaded:document.fonts.check('16px "'+getComputedStyle(svg.querySelector('text')).fontFamily.replaceAll('"','')+'"')};
        }''')
        # Element screenshots retain ancestor overflow clips. Export the entire SVG,
        # even when the reader's horizontally scrollable card is narrower than it.
        card=page.locator('.diagram')
        previous_overflow=card.evaluate("node => { const old=node.style.overflow; node.style.overflow='visible'; return old; }")
        try:
            page.locator("svg").screenshot(path=str(output(root,f'rendered/{view["id"]}.png')),timeout=30000)
        finally:
            card.evaluate('(node, value) => node.style.overflow=value',previous_overflow)
        page.screenshot(path=str(output(root,f'validation/{view["id"]}-page.png')),full_page=True,timeout=30000)
        browser.close()
        info["remote_requests_blocked"]=requested
        info["visual_review"]="visual-review-not-run"
        return info
