import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CARD = 'docs/experiments/sample.md'
TOOL = 'scripts/research_graph.py'


class ResearchGraphTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for directory in ('docs/experiments', 'scripts', 'work/analysis'):
            (self.root / directory).mkdir(parents=True)
        shutil.copyfile(ROOT / TOOL, self.root / TOOL)
        (self.root / 'scripts/helper.py').write_text('# Synthetic control.\n')
        runs = {}
        versions = []
        for build, suffix, module, digit in (
            ('C1.62', '0162', 'eg1850_mas_0162a', '6'),
            ('C1.70', '0170', 'eg1850_mas_01700', '7'),
        ):
            runs[build] = {'module': module, 'sha256': digit * 64, 'status': 'PASS'}
            versions.append({
                'file': f'Z6_2_{suffix}.bin',
                'modules': [{'name': module, 'sha256': digit * 64, 'size': 4096}],
            })
        (self.root / 'work/analysis/version_comparison.json').write_text(
            json.dumps({'versions': versions}))
        self.record = {
            'id': 'exp.example', 'label': 'Separate event groups', 'anchor': 'test-evidence',
            'runs': runs, 'scripts': ['scripts/helper.py'],
            'conditions': 'Two simulated waiters share a mask.', 'limits': 'One delivery.',
            'nodes': [{'id': 'claim.test', 'label': 'One event wakes both waiters.',
                       'evidence': ['emulated'], 'hypothesis': 'refuted'}], 'edges': [],
        }
        self.write_card()
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'add', '-f', '.'], cwd=self.root, check=True)

    def write_card(self):
        (self.root / CARD).write_text(
            '<a id="test-evidence"></a>\n\nOnly the matching waiter woke.\n\n'
            '<!-- research-graph -->\n```json\n' + json.dumps(self.record) + '\n```\n')

    def cli(self, *args):
        return subprocess.run([sys.executable, '-B', TOOL, *args], cwd=self.root,
                              capture_output=True, text=True)

    def assert_rejected(self, detail):
        self.write_card()
        result = self.cli('validate')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(detail, result.stderr + result.stdout)
        self.assertNotIn('Traceback', result.stderr)

    def test_reference_to_missing_section(self):
        self.record['nodes'][0]['anchor'] = 'absent-section'
        self.assert_rejected('absent-section')

    def test_module_from_other_build(self):
        self.record['runs']['C1.70']['module'] = self.record['runs']['C1.62']['module']
        self.assert_rejected('C1.70')

    def test_changed_master_digest(self):
        self.record['runs']['C1.70']['sha256'] = '8' * 64
        self.assert_rejected('SHA-256')

    def test_opposite_relations_in_one_scope(self):
        self.record['edges'] = [['exp.example', 'supports', 'claim.test']]
        self.assert_rejected('contradictory')

    def test_blocked_build_does_not_inherit_other_builds_observation(self):
        self.record['runs']['C1.62']['status'] = 'BLOCKED'
        self.assert_rejected('builds')
        self.record['nodes'][0]['builds'] = ['C1.70']
        self.write_card()
        self.assertEqual(self.cli('validate').returncode, 0)
        result = self.cli('context', 'claim.test', '--build', 'C1.62')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no registered information', result.stderr)

    def test_dangling_relation(self):
        self.record['edges'] = [['claim.test', 'depends_on', 'claim.missing']]
        self.assert_rejected('claim.missing')

    def test_untracked_card_does_not_register_duplicate_claims(self):
        private_copy = self.root / 'docs/experiments/unpublished.md'
        shutil.copyfile(self.root / CARD, private_copy)
        result = self.cli('validate')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_control_pass_is_separate_from_refutation(self):
        result = self.cli('context', 'claim.test', '--build', 'C1.70',
                          '--limit', '1', '--format', 'json')
        self.assertEqual(result.returncode, 0, result.stderr)
        context = json.loads(result.stdout)
        claim, = context['nodes']
        self.assertEqual(claim['id'], 'claim.test')
        self.assertEqual(context['omitted_nodes'], 1)  # Its experiment is one hop away.
        self.assertEqual(claim['hypothesis'], 'refuted')
        self.assertEqual(claim['evidence'], ['emulated'])
        self.assertEqual(claim['source'], CARD + '#test-evidence')
        self.assertEqual(set(claim['runs']), {'C1.70'})
        self.assertEqual(claim['runs']['C1.70']['status'], 'PASS')
        self.assertEqual(claim['runs']['C1.70']['sha256'], '7' * 64)
