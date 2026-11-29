import unittest
from pathlib import Path

from jinja2 import Environment, FileSystemLoader


class DependencyInterfaceReader(unittest.TestCase):
    def test_operation_links_to_consuming_code_and_cited_source(self):
        templates = Path(__file__).resolve().parents[2] / 'assets/templates/html'
        template = Environment(loader=FileSystemLoader(templates), autoescape=True).get_template(
            'dependency-interfaces.html.j2')
        dependency = {'name': '文件存储', 'technology': 'Filesystem', 'responsibility': '保存原件'}
        payload = {
            'entities': {'store': dependency, 'uploads': {'name': '上传组件'},
                         'writer': {'name': 'write_blob'}},
            'evidence': [{'id': 'write', 'source': 'app', 'path': 'upload.py', 'line': 9},
                         {'id': 'read', 'source': 'app', 'path': 'read.py', 'line': 3}],
            'workflow': {'current': {'code_files': {'app:upload.py': {'page': 'code/abcd.html'}}}},
        }
        view = {'id': 'storage_contract', 'parent_entity': 'store', 'dependency_interfaces': [
            {'consumer': 'uploads', 'operation': 'write(<bytes>)', 'code_view': 'upload_code',
             'code_entity': 'writer', 'evidence_refs': ['write']}]}
        for has_snapshot in (True, False):
            with self.subTest(has_snapshot=has_snapshot):
                if not has_snapshot:
                    del payload['workflow']['current']['code_files']
                page = template.render(payload=payload, view=view, prefix='../')
                self.assertIn('Filesystem', page)
                self.assertIn('保存原件', page)
                self.assertIn('<th scope="row">上传组件</th><td>write(&lt;bytes&gt;)</td>', page)
                self.assertIn('href="../views/upload_code.html#ref=entity:writer&amp;entity=writer'
                              '&amp;from_view=storage_contract&amp;from_entity=uploads"', page)
                expected = '../code/abcd.html#L9' if has_snapshot else '../evidence.md#write'
                self.assertIn(f'href="{expected}"', page)
                self.assertNotIn('read.py', page)
