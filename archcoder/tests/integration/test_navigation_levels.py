import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from lib.view_directory import compile_directory, allowed_names
from lib.view_scope import scope_errors


class NavigationLevels(unittest.TestCase):
    def test_directory_uses_only_depicted_direct_owned_names(self):
        entities = {k: dict(name=k, kind=kind, parent=owner) for k, kind, owner in [
            ('system','system',None), ('api','container','system'), ('db','datastore','system'),
            ('worker','component','api'), ('hidden','component','api'),
            ('remote','component','another_app'), ('row','record','db'), ('run','function','worker'), ('method','method','worker')]}
        home = dict(id='home',kind='context',focus_entity='system',entity_refs=['system'])
        apps = dict(id='apps',kind='container',parent_view='home',parent_entity='system',
                    description_name='system',entity_refs=['system','api','db'])
        parts = dict(id='parts',kind='component',parent_view='apps',parent_entity='api',focus_entity='api',
                     description_name='api',entity_refs=['api','worker','remote'])
        code = dict(id='code',kind='class',parent_view='parts',parent_entity='worker',
                    description_name='worker',entity_refs=['worker','db','run','method'])
        aux = [dict(id=k, kind=k, description_name=label, parent_view='apps') for k,label in
               [('sequence','请求与响应'),('er','订单与付款'),('deployment','本地开发拓扑')]]
        views = [home,apps,parts,code,*aux]
        directory = compile_directory(views,'home',entities)
        self.assertEqual(directory['name_sets']['parts'], {'worker':'worker'})
        groups = {g['id']: g for g in directory['groups']}
        self.assertEqual([x['label'] for x in groups['system']['entries']], ['系统上下文'])
        self.assertEqual([x['label'] for x in groups['container']['entries']], ['容器图'])
        self.assertEqual([x['label'] for x in groups['component']['entries']], ['api'])
        self.assertEqual(groups['component']['entries'][0]['view'], 'parts')
        self.assertEqual(groups['code']['entries'][0]['view'], 'code')
        for group, kind in [('container','container'),('component','component'),('code','class')]:
            for row in groups[group]['entries']:
                for vid in row['targets']:
                    self.assertEqual(next(v['kind'] for v in views if v['id']==vid), kind)
        # Availability follows registered implementation, independent of entity kind.
        db_parts = dict(parts,id='storage',parent_entity='db',description_name='db',entity_refs=['db'])
        extra = compile_directory(views+[db_parts],'home',entities)
        self.assertEqual(next(g for g in extra['groups'] if g['id']=='component')['entries'][1]['view'], 'storage')
        fewer = compile_directory([v for v in views if v != code],'home',entities)
        self.assertEqual(next(g for g in fewer['groups'] if g['id']=='code')['entries'], [])
        lookup = {v['id']:v for v in views}
        for wrong in (dict(home,entity_refs=['system','api']), dict(apps,entity_refs=['worker','db']),
                      dict(parts,entity_refs=['api','worker','run'])):
            self.assertTrue(scope_errors(wrong,entities,lookup))
        self.assertFalse(scope_errors(dict(parts,entity_refs=['api','worker','db']),entities,lookup))
        for key,vid in [('data','er'),('deployment','deployment'),('behavior','sequence')]:
            self.assertEqual(groups[key]['views'], [vid])
        alternate = dict(parts,id='worker_projection',scope='任务执行器如何协作？')
        combined = compile_directory(views+[alternate],'home',entities)
        component_rows = next(g['entries'] for g in combined['groups'] if g['id']=='component')
        self.assertEqual([r['label'] for r in component_rows],['api'])
        self.assertEqual(component_rows[0]['targets'],['parts','worker_projection'])
        for bad in [dict(code, parent_entity='remote',description_name='remote'),
                    dict(code,parent_entity='hidden',description_name='hidden'),
                    dict(code,parent_view='apps'),dict(code,description_name='其他主题'),
                    dict(parts,parent_view='parts'),dict(parts,parent_view=None)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_directory([home,apps,parts,dict(bad,id='invalid')],'home',entities)
        for view in aux[1:]:
            for label in ['如何生成记录？','概览','']:
                with self.assertRaises(ValueError):
                    compile_directory([home,dict(view,description_name=label)],'home',entities)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            allowed_names(apps,{**entities,'db':dict(entities['db'],name='api')})
        renamed={**entities,'db':dict(entities['db'],name='数据库')}
        self.assertEqual(allowed_names(apps,renamed)['db'],'数据库')

    def test_systems_in_a_landscape_keep_their_level_and_distinct_destinations(self):
        entities = {key: dict(kind='system',name=key.upper()) for key in ['one','two']}
        landscape = dict(id='home',kind='landscape',entity_refs=list(entities),description_name='平台全景')
        context = dict(id='two_detail',kind='context',entity_refs=['two'],description_name='TWO')
        directory = compile_directory([landscape,context],'home',entities)
        groups = {g['id']:g['entries'] for g in directory['groups']}
        self.assertEqual([(r['label'],r['view']) for r in groups['system']],
                         [('系统全景','home'),('系统上下文','two_detail')])
        self.assertFalse(groups['container'])

    def test_langgraph_has_its_own_directory_and_preserves_owned_drills(self):
        entities = {key: dict(kind=kind, name=key, parent=parent) for key,kind,parent in [
            ('system','system',None),('app','container','system'),('runner','component','app')]}
        views = [
            dict(id='home',kind='context',entity_refs=['system']),
            dict(id='apps',kind='container',description_name='system',parent_view='home',parent_entity='system',entity_refs=['app']),
            dict(id='parts',kind='component',description_name='app',parent_view='apps',parent_entity='app',entity_refs=['runner']),
            dict(id='code',kind='class',description_name='runner',parent_view='parts',parent_entity='runner',entity_refs=[]),
            dict(id='graph',kind='langgraph',description_name='runner',parent_view='parts',parent_entity='runner',entity_refs=[]),
            dict(id='unbound',kind='langgraph',description_name='standalone',parent_view='home',entity_refs=[]),
        ]
        directory = compile_directory(views,'home',entities)
        groups = {g['id']:g for g in directory['groups']}
        self.assertEqual(groups['langgraph']['title'],'LangGraph 图')
        self.assertEqual([r['view'] for r in groups['langgraph']['entries']],['graph','unbound'])
        self.assertEqual(groups['code']['entries'][0]['targets'],['code'])
        self.assertEqual(directory['drill_targets']['parts']['runner'],['code','graph'])

    def test_nested_names_and_ownership(self):
        from lib.view_scope import bind_nested_name
        from lib.registry import check_source_mapping
        from lib.authoring import title
        entities = {'api': {'name': '应用服务', 'kind': 'container'},
                    'routes': {'name': '资料接口', 'kind': 'component', 'parent': 'api'},
                    'other': {'name': '其他服务', 'kind': 'container'}}
        view = dict(id='components', kind='component', notation='C4 Component', parent_view='apps',
                    parent_entity='api', description_name='随意命名', entity_refs=['api','routes'],
                    alias_map={'host':'api','handler':'routes'})
        parents = {'apps': {'entity_refs': ['api']}}
        source='@startuml\nContainer_Boundary(host, $N_host) {\nComponent(handler, $N_handler)\n}\n@enduml'
        for name in ['应用服务','新名称']:
            entities['api']['name']=name
            bind_nested_name(view,entities)
            self.assertEqual(title({},view),'组件图 · '+name)
            self.assertEqual(view['focus_entity'],'api')
            self.assertFalse(scope_errors(view,entities,parents))
            self.assertFalse(check_source_mapping(source,view,entities))
        self.assertTrue(check_source_mapping(source.replace('$N_handler','"临时名称"')+"\n' $N_handler",view,entities))
        caption_only = source.replace('Component(handler, $N_handler)', 'caption $N_handler')
        self.assertTrue(any('depicted nodes' in e for e in check_source_mapping(caption_only,view,entities)))
        self.assertTrue(scope_errors(dict(view,focus_entity='other'),entities,parents))
        self.assertTrue(scope_errors(dict(view,parent_entity='other'),entities,parents))
        entities['routes']['parent']='other'
        self.assertTrue(check_source_mapping(source,view,entities))
        support=dict(view,kind='sequence',description_name='资料上传')
        bind_nested_name(support,entities)
        self.assertEqual(support['description_name'],'资料上传')
