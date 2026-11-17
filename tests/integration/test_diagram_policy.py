"""Diagram omissions are explicit and cannot bypass delivery or code-focus coverage."""
import copy
import os
from pathlib import Path
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL/'scripts'))
from demo import create
from lib import analysis, workspace as ws
from lib.common import KINDS, read_yaml, write_yaml
from lib.diagram_policy import REQUIRED
from lib.validation import validate_bundle


class DiagramPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.repo = create(Path(cls.tmp.name)/'sample')
        cls.author = ws.workspace(cls.repo)/'as-is'
        cls.original = read_yaml(cls.author/'coverage.yaml')
        cls.model, cls.manifest, errors = validate_bundle(cls.author)
        assert not errors, errors

    def setUp(self):
        self.data = copy.deepcopy(self.original)
        self.views = copy.deepcopy(self.manifest)

    def report(self):
        write_yaml(self.author/'coverage.yaml', self.data)
        return analysis.coverage(self.author, self.model, self.views)

    def test_five_required_kinds_with_explicit_optional_omissions_can_be_complete(self):
        result = self.report()
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(len(result['diagram_assessments']), 12)
        self.assertEqual({v['kind'] for v in self.views['views']}, set(REQUIRED))
        analysis.write_summary(self.author, result)
        summary = (self.author/'coverage.md').read_text()
        self.assertIn('已有图覆盖', summary)
        self.assertIn('不适用', summary)
        self.assertIn('orders.py:submit', summary)

    def test_each_mandatory_kind_missing_blocks_even_partial_delivery(self):
        for kind in REQUIRED:
            with self.subTest(kind=kind):
                self.views = copy.deepcopy(self.manifest)
                self.views['views'] = [v for v in self.views['views'] if v['kind'] != kind]
                self.data['claim'] = 'partial'
                self.assertIn('diagram '+kind+': mandatory diagram missing', self.report()['errors'])

    def test_mandatory_kind_cannot_be_waived_or_substituted(self):
        for kind in REQUIRED:
            for decision in ('not-applicable', 'covered-by-other', 'unassessed', 'insufficient-evidence'):
                with self.subTest(kind=kind, decision=decision):
                    self.data = copy.deepcopy(self.original)
                    self.data['diagram_assessments'][kind]['decision'] = decision
                    self.assertTrue(any('mandatory C4/sequence' in e for e in self.report()['errors']))

    def test_every_kind_must_be_evaluated_with_inspected_basis(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.data = copy.deepcopy(self.original)
                del self.data['diagram_assessments'][kind]
                self.assertEqual(self.report()['status'], 'invalid')
        self.data = copy.deepcopy(self.original)
        self.data['diagram_assessments']['er']['evidence_refs'] = []
        self.assertTrue(any('inspected evidence' in e for e in self.report()['errors']))

    def test_unknown_optional_kind_is_partial_not_complete(self):
        for decision in ('unassessed', 'insufficient-evidence'):
            self.data = copy.deepcopy(self.original)
            self.data['diagram_assessments']['state'].update(decision=decision, rationale='Lifecycle implementation still needs inspection')
            self.assertTrue(any('Complete coverage' in e for e in self.report()['errors']))
            self.data['claim'] = 'partial'
            result = self.report()
            self.assertEqual(result['errors'], [])
            self.assertEqual(result['status'], 'partial')
            self.assertTrue(any(g['id'] == 'diagram state' for g in result['gaps']))

    def test_optional_required_is_not_just_a_future_promise(self):
        self.data['claim'] = 'partial'
        self.data['diagram_assessments']['state']['decision'] = 'required'
        self.assertTrue(any('required decision must reference' in e for e in self.report()['errors']))

    def test_substitute_must_exist_and_answer_the_same_capability(self):
        self.data['diagram_assessments']['activity']['view_refs'] = ['nonexistent']
        self.assertTrue(any('unknown view_refs' in e for e in self.report()['errors']))
        self.data = copy.deepcopy(self.original)
        self.data['obligations'][1]['diagram_needs'].append('activity')
        self.assertTrue(any('data: covered capability lacks activity' in e for e in self.report()['errors']))
        self.data['obligations'][1]['view_refs'].append('checkout')
        self.assertEqual(self.report()['errors'], [])

    def test_data_only_class_does_not_satisfy_unrepresented_core_logic(self):
        self.data['code_review']['targets'] = [t for t in self.data['code_review']['targets'] if t['role'] != 'core-logic' or t['ref'] == 'entity:order']
        self.assertTrue(any('checkout: covered core capability lacks class/code detail' in e for e in self.report()['errors']))

    def test_identified_security_classes_cannot_be_omitted(self):
        self.data['code_review']['targets'] = [t for t in self.data['code_review']['targets'] if t['role'] != 'security-risk']
        self.data['claim'] = 'partial'
        self.assertTrue(any('identified security risks' in e for e in self.report()['errors']))

    def test_code_target_must_be_present_in_a_class_view(self):
        self.data['code_review']['targets'][0]['ref'] = 'entity:caller'
        self.assertTrue(any('not drawn' in e for e in self.report()['errors']))
        self.data = copy.deepcopy(self.original)
        self.data['code_review']['targets'][0]['view_refs'] = ['checkout']
        self.assertTrue(any('require existing class views' in e for e in self.report()['errors']))

    def test_unassessed_security_cannot_be_called_complete(self):
        review = self.data['code_review']
        review.update(security_status='unassessed', security_obligation_refs=[])
        review['targets'] = [t for t in review['targets'] if t['role'] != 'security-risk']
        self.assertTrue(any('Complete coverage' in e for e in self.report()['errors']))
        self.data['claim'] = 'partial'
        self.assertEqual(self.report()['errors'], [])

    def test_upgrade_preserves_old_work_without_inventing_assessments(self):
        self.data['schema_version'] = 1
        self.data.pop('diagram_assessments');self.data.pop('code_review')
        for row in self.data['obligations']:
            row.pop('diagram_needs')
        self.assertIn('run analysis-start', self.report()['errors'][0])
        analysis.start(self.author, self.model)
        upgraded = read_yaml(self.author/'coverage.yaml')
        self.assertEqual(upgraded['schema_version'], 2)
        self.assertEqual(upgraded['scope'], self.original['scope'])
        self.assertEqual(upgraded['obligations'][0]['code_detail'], self.original['obligations'][0]['code_detail'])
        self.assertEqual(upgraded['diagram_assessments']['er']['decision'], 'unassessed')
        self.assertEqual(upgraded['code_review']['security_status'], 'unassessed')
        self.assertEqual(upgraded['code_review']['targets'], [])
        self.assertTrue(analysis.coverage(self.author, self.model, self.views)['errors'])


@unittest.skipUnless(os.environ.get('ARCHCODER_BROWSER_TESTS') == '1', 'Requires permitted Chromium and native rendering')
class DiagramPolicyBrowser(unittest.TestCase):
    def test_real_five_kind_reader_assessment_and_hierarchy(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp:
            repo = create(Path(tmp)/'sample')
            result = ws.render(repo, 'as-is')
            self.assertEqual(result['failed'], [])
            build = repo/'.cache/archcoder/as-is'
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto((build/'index.html').as_uri())
                page.locator('.ac-analysis-coverage > summary').click()
                page.locator('.ac-diagram-assessment > summary').click()
                self.assertEqual(page.locator('.ac-assessment-table tbody tr').count(), 12)
                self.assertEqual(page.locator('.ac-assessment-table tbody tr small').count(), 5)
                self.assertIn('已有图覆盖', page.locator('.ac-assessment-table').inner_text())
                page.locator('.ac-analysis-coverage > summary').click()
                # The same entity has both a container destination and internal
                # components: the context entry must not skip the container level.
                page.locator('.light-diagram .drill-badge').first.click()
                page.wait_for_url('**/views/containers.html*')
                page.locator('.light-diagram .drill-badge').first.click()
                frame = page.frame_locator('#drill-items iframe')
                frame.locator('body[data-view="components"]').wait_for()
                frame.locator('.light-diagram [data-entity-id="submission"] .drill-badge').click()
                frame.locator('body[data-view="order_model"]').wait_for()
                self.assertIn('submit(order)', frame.locator('.light-diagram svg').text_content())
                self.assertFalse(errors, errors)
                browser.close()


if __name__ == '__main__':
    unittest.main()
