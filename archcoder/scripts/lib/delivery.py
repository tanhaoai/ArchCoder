"""Offline reader acceptance and a portable two-mode artifact package."""
from __future__ import annotations
import json
import zipfile
from pathlib import Path
from .common import digest, write_json
from . import workspace as ws


def browser_check(build):
    from playwright.sync_api import sync_playwright
    build=Path(build);report={'status':'failed','checks':[]};errors=[];remote=[]
    try:
        record=json.loads((build/'build-manifest.json').read_text())
        data=json.loads((build/'manifest.json').read_text())
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page(viewport={'width':1440,'height':1000})
            page.on('pageerror',lambda error:errors.append(str(error)))
            def intercept(route):
                if route.request.url.startswith(('file:','data:','about:','blob:')):route.continue_()
                else:remote.append(route.request.url);route.abort()
            page.route('**/*',intercept)
            for view in data['views'].values():
                path=build/('index.html' if view['id']==data['home'] else 'views/'+view['id']+'.html')
                page.goto(path.as_uri());page.locator('.ac-element-index > summary').click();page.locator('#ac-index button').first.click()
                assert page.locator('#detail h2').is_visible()
                assert page.get_by_role('button',name='复制定位信息',exact=True).is_visible()
                if not page.locator('#ac-compare').is_disabled():
                    page.locator('#ac-compare').check()
                    assert page.locator('#ac-pair-workspace').is_visible()
                    assert page.locator('.ac-pair-cell').evaluate_all('(ns)=>ns.map(n=>n.dataset.mode)')==['to-be','as-is']
                    page.locator('[data-filter=all]').click()
                    if page.locator('.ac-difference').count():
                        page.locator('.ac-difference').first.click()
                        assert page.get_by_role('button',name='复制定位信息',exact=True).is_visible()
                    else:
                        page.locator('#ac-compare').uncheck()
                        page.locator('#ac-index button').first.click()
                heading=page.locator('#detail h2').inner_text()
                page.locator('#theme').click();page.locator('#theme').click()
                page.reload();assert not page.locator('.ac-element-index').evaluate('(n)=>n.open')
                assert page.locator('#detail h2').inner_text()==heading, 'Reload lost the selected reference/difference'
                page.screenshot(path=str(build/'validation'/f"{view['id']}-reader.png"),full_page=True)
                report['checks'].append(view['id']+': reference, details, comparison, theme, reload')
            for file in data.get('workflow',{}).get('current',{}).get('code_files',{}).values():
                page.goto((build/file['page']).as_uri()+'#L1')
                assert page.locator('.line').count() >= max(1,file['lines'])
                assert page.locator('#L1').is_visible()
                page.locator('#line').fill(str(min(2,max(1,file['lines']))))
                page.get_by_role('button',name='定位',exact=True).click()
                assert page.url.endswith('#L'+str(min(2,max(1,file['lines']))))
                report['checks'].append(file['path']+': full source, line navigation')
            from .identities import retired_views
            current=data.get('workflow',{}).get('current')
            for retired in retired_views(current) if current else []:
                page.goto((build/'views'/f'{retired}.html').as_uri())
                links=page.locator('a').evaluate_all('(nodes)=>nodes.map(n=>n.href)')
                assert links, 'Retired view has no replacement choices'
                for link in links:
                    page.goto(link)
                    assert page.locator('#detail h2').is_visible(), 'Replacement reference did not resolve'
                report['checks'].append(retired+': retired view replacement references')
            browser.close()
        if errors or remote:raise ValueError(str({'page_errors':errors,'remote_requests':remote}))
        report.update(status='passed',navigation_outputs=record['navigation_outputs'])
    except Exception as exc:report['error']=str(exc)[:2000]
    write_json(build/'validation/interactive.json',report)
    return report


def discard_packaged_mode(build, mode):
    """A combined offline archive containing the old mode is stale after a clean."""
    archive = build.parent/'dist'/'archcoder.zip'
    if archive.resolve() != archive or not archive.is_file():
        return
    try:
        with zipfile.ZipFile(archive) as bundle:
            if f'{mode}/.archcoder-build' not in bundle.namelist() or 'README.txt' not in bundle.namelist():
                return
            with bundle.open('README.txt') as readme:
                owned = readme.readline(28).rstrip() == b'ArchCoder offline diagrams'
    except zipfile.BadZipFile:
        return
    if owned:
        archive.unlink()


def package_workspace(repo):
    """Package only the current two modes; Git manages history."""
    import blueprints
    from types import SimpleNamespace
    root=Path(repo).resolve()/ws.BUILD;settings=ws.config(repo)
    if not settings['latest']:raise ValueError('Render at least one mode first')
    for mode,revision in settings['latest'].items():
        base=ws.load_baseline(repo,mode,revision)
        if ws.stale(repo,base):raise ValueError('Latest baseline stale: '+revision)
        result=blueprints.check(SimpleNamespace(bundle=str(ws.build_path(repo,base))))
        if result['status']!='passed':raise ValueError(revision+': delivery checks failed; run browser-check and review screenshots')
    archive=root/'dist/archcoder.zip';archive.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for mode in ws.MODES:
            for path in sorted((root/mode).rglob('*')):
                if path.is_file() and not path.is_symlink() and not any(part in {'generated','dist','__pycache__'} or __import__('re').fullmatch(r'[TA][a-f0-9]{12}',part) for part in path.relative_to(root).parts):
                    z.write(path,path.relative_to(root))
        z.writestr('README.txt','ArchCoder offline diagrams\nOpen the selected mode index.html below. All references and comparison links are local.\n'+
                   '\n'.join(f'{m}/index.html' for m in settings['latest'])+
                   '\nThese are the current generated results. Regenerate after code changes; Git manages history.\n')
    return {'archive':str(archive),'sha256':digest(archive)}
