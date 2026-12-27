"""Synthetic tests: no private inputs, guest, disk filling or real captures."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import research_artifacts as evidence
import research_storage as storage


class Storage(unittest.TestCase):
    def setUp(self):
        tree = tempfile.TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.root = Path(tree.name)
        mock = patch.object(storage, 'free', return_value=storage.RESERVE + 10)
        self.free = mock.start()
        self.addCleanup(mock.stop)

    def test_budget_is_shared_and_reused(self):
        reserve = storage.reserve
        with reserve(self.root, 7):
            with self.assertRaises(RuntimeError):
                with reserve(self.root, 4):
                    self.fail('double booked')
            with reserve(self.root, 3):
                with self.assertRaises(RuntimeError):
                    with reserve(self.root, 1):
                        self.fail('breached floor')
        with reserve(self.root, 10):
            # Also exercise a reused slot while another process checks the budget.
            script = ("import research_storage as s,sys; from pathlib import Path; "
                      "s.free=lambda root:s.RESERVE+10; "
                      "s.reserve(Path(sys.argv[1]),1).__enter__()")
            result = subprocess.run([sys.executable, '-B', '-c', script, str(self.root)],
                                    cwd=Path(storage.__file__).parent, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b'BLOCKED:', result.stderr)
        self.assertEqual(len(list(self.root.glob('*.lease'))), 2)
        with self.assertRaises(ValueError):
            with reserve(self.root, -1):
                self.fail()

    def test_success_and_independent_acceptance_required(self):
        cmd = [sys.executable, '-c', "from pathlib import Path; import os;"
               "assert 'LAB_W1' not in os.environ;"
               "Path(os.environ['Z6_SCRATCH'],'item').write_text('measured')"]
        check = [sys.executable, '-c', "from pathlib import Path; import os;"
                 "assert Path(os.environ['Z6_SCRATCH'],'item').read_text()=='measured'"]
        fail = [sys.executable, '-c', 'raise SystemExit(4)']
        with patch.dict(os.environ, LAB_W1='1'):
            first = storage.run(self.root, 'stage', 1, cmd)
            with self.assertRaises(subprocess.CalledProcessError):
                storage.run(self.root, 'stage', 1, cmd, fail)
            with self.assertRaises(subprocess.CalledProcessError):
                storage.run(self.root, 'stage', 1, fail, check)
            self.assertTrue(storage.run(self.root, 'stage', 1, cmd, check)['accepted'])
        self.assertTrue((self.root/'stage'/first['scratch']/'item').is_file())
        self.assertEqual(len(list((self.root/'stage').glob('scratch-*'))), 3)
        with self.assertRaises(ValueError):
            storage.run(self.root, '../outside', 1, cmd)
        with self.assertRaises(ValueError):
            storage.run(self.root, 'stage', 1, cmd, full='   ')

    def test_replaced_scratch_stays(self):
        cmd = [sys.executable, '-c', "from pathlib import Path; import os;"
               "p=Path(os.environ['Z6_SCRATCH']); p.rename(p.parent/'old'); p.mkdir()"]
        with self.assertRaises(RuntimeError):
            storage.run(self.root, 'stage', 1, cmd, [sys.executable, '-c', 'pass'])
        self.assertEqual(len(list((self.root/'stage').iterdir())), 2)

    def test_budget_alias_and_link_never_create_a_stage(self):
        actual = self.root/'actual'
        actual.mkdir()
        link = self.root/'work'
        link.symlink_to(actual)
        for root, name in [(link, 'unexpected'), (actual, '.STORAGE'), (actual, '.storage')]:
            with self.assertRaises(ValueError):
                storage.run(root, name, 1, [sys.executable, '-c', 'pass'])
        self.assertEqual(list(actual.iterdir()), [])

    def test_empty_measurement_cannot_be_sealed(self):
        (self.root/'w1-2.bin').touch()
        output = self.root/'receipt'
        with self.assertRaises(ValueError):
            evidence.collect(self.root, output)
        self.assertFalse(output.exists())

    def test_select_rebuild_and_reject_false_pass(self):
        source = self.root/'source'
        source.mkdir()
        (source/'regs-3.bin').write_bytes(b'r')
        (source/'rows-15.bin').write_bytes(b'transactions')
        w1 = source/'w1-2.bin'
        w1.write_bytes(b'frame')
        meta, target, all_files = (self.root/n for n in ('minimal', 'target', 'full'))
        self.assertEqual(evidence.collect(source, meta)['saved'], 0)
        self.assertEqual(evidence.collect(source, target, ['w1-2.bin'])['saved'], 1)
        self.assertEqual(evidence.collect(source, all_files, full='verify all')['saved'], 3)
        manifest = meta/'auxiliary.json'
        self.assertEqual(manifest.read_bytes(), (all_files/'auxiliary.json').read_bytes())
        (source/'rows-15.bin').rename(source/'rows-30.bin')
        result = evidence.restore(manifest, [source], self.root/'view')
        self.assertEqual(result['restored'], 3)
        self.assertEqual(evidence.inventory(self.root/'view'), evidence.inventory(all_files))
        with self.assertRaises(FileExistsError):
            evidence.restore(manifest, [source], self.root/'view')
        (source/'input-2.bin').write_bytes(w1.read_bytes())
        w1.write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, 'BLOCKED'):
            evidence.restore(manifest, [source], self.root/'missing')
        self.assertFalse((self.root/'missing').exists())
        with self.assertRaises(ValueError):
            evidence.collect(source, self.root/'none', ['input-3.bin'])
        for bad in ['{}', '{"../x":[1,"z"]}', '{"a":1,"a":2}']:
            manifest.write_text(bad)
            with self.assertRaises(ValueError):
                evidence.restore(manifest, [source], self.root/'bad')
        w1.unlink()
        w1.symlink_to(source/'input-2.bin')
        with self.assertRaises(ValueError):
            evidence.inventory(source)

    def test_scene_command_uses_exclusive_destination(self):
        with patch('run_w8_full_movie.scene', side_effect=lambda p: p.write_bytes(b'x')):
            with self.assertRaisesRegex(ValueError, 'drift'):
                evidence.canonical_scene(self.root/'bad')
        existing = self.root/'input'
        existing.write_bytes(b'untouched')
        with self.assertRaises(FileExistsError):
            evidence.canonical_scene(existing)
        self.assertEqual(existing.read_bytes(), b'untouched')
