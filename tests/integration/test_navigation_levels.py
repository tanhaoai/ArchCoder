import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from lib.interactive import navigation_groups


class NavigationLevels(unittest.TestCase):
    def test_scope_then_kind_not_global_diagram_families(self):
        views = [
            {'id': 'home', 'kind': 'context'},
            {'id': 'micro_sequence', 'kind': 'sequence', 'parent_view': 'components'},
            {'id': 'macro_sequence', 'kind': 'sequence', 'parent_view': 'containers'},
            {'id': 'code', 'kind': 'class', 'parent_view': 'components'},
            {'id': 'components', 'kind': 'component', 'parent_view': 'containers'},
            {'id': 'database', 'kind': 'er', 'parent_view': 'components', 'navigation_level': 'container'},
            {'id': 'deploy', 'kind': 'deployment'},
            {'id': 'containers', 'kind': 'container'},
        ]
        groups = navigation_groups(views, 'home')
        self.assertEqual(groups[0]['views'], ['containers', 'deploy', 'database', 'macro_sequence'])
        self.assertEqual(groups[1]['views'], ['components', 'micro_sequence'])
        self.assertEqual(groups[2]['views'], ['code'])
        self.assertEqual(len({v for g in groups for v in g['views']}), len(views)-1)
