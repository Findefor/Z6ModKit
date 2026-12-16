"""Public byte-oracle controls on synthetic RAM only. No firmware execution."""

from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_safety_state_binding as binding
    from check_safety_restore_inventory import refresh_views


class BindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, _, cls.rows = binding.inputs()
        cls.old = b'\x11' * 8192
        cls.new = b'\xe7' * 8192

    def setUp(self):
        self.cpu = binding.Uc(binding.UC_ARCH_ARM, binding.UC_MODE_THUMB)
        self.cpu.mem_map(binding.RAM, 0x40000)
        for row in self.rows:
            fields = (row.number, row.source, binding.WORK + row.start, row.length, row.refresh)
            self.cpu.mem_write(binding.TABLE + row.number*20, struct.pack('<5I', *fields))
        self.cpu.mem_write(binding.READY, struct.pack('<2I', 0, 1))

    def observe(self, n=8192, ready=0):
        return binding.require_state(self.cpu, self.rows, self.old, self.new, n, ready, 1,
                                     destinations=True)

    def test_prefix_order_and_one_byte_late_at_each_boundary(self):
        for n in (0, 3628, 8168, 8192):
            with self.subTest(n=n):
                self.cpu.mem_write(binding.WORK, self.new[:n] + self.old[n:])
                self.assertEqual(self.observe(n), [n, 0])
                if n:
                    self.cpu.mem_write(binding.WORK+n-1, self.old[:1])
                    with self.assertRaises(AssertionError):
                        self.observe(n)
        self.cpu.mem_write(binding.WORK, self.old[:-3628] + self.new[-3628:])
        with self.assertRaises(AssertionError):
            self.observe(3628)

    def test_child_projection_and_each_invisible_byte_fail_full_copy(self):
        children = refresh_views(self.rows, self.old, self.new)
        self.cpu.mem_write(binding.WORK, children)
        with self.assertRaises(AssertionError):
            self.observe()
        self.cpu.mem_write(binding.WORK, self.new)
        gaps = [i for i, v in enumerate(children) if v == self.old[i]]
        self.assertEqual(len(gaps), 60)
        for offset in gaps:
            self.cpu.mem_write(binding.WORK+offset, self.old[:1])
            with self.assertRaises(AssertionError):
                self.observe()
            self.cpu.mem_write(binding.WORK+offset, self.new[:1])

    def test_binding_and_publication_are_not_inferred_from_matching_bytes(self):
        self.cpu.mem_write(binding.WORK, self.new)
        with self.assertRaises(AssertionError):
            self.observe(ready=1)
        self.cpu.mem_write(binding.READY, struct.pack('<I', 1))
        self.assertEqual(self.observe(ready=1), [8192, 1])
        for offset in (4, 8):
            address = binding.TABLE + 8*20 + offset
            saved = bytes(self.cpu.mem_read(address, 4))
            self.cpu.mem_write(address, bytes(4))
            with self.assertRaises(AssertionError):
                self.observe(ready=1)
            self.cpu.mem_write(address, saved)

    def test_indistinguishable_source_byte_invalidates_the_control(self):
        self.cpu.mem_write(binding.WORK, self.new)
        prior = self.old[:-1] + self.new[-1:]
        with self.assertRaises(AssertionError):
            binding.require_state(self.cpu, self.rows, prior, self.new, 8192, 0, 1, True)

    def test_wrong_local_input_rejected_before_scatter(self):
        with patch.object(binding.ExFirmware, 'initial_ram') as scatter:
            with self.assertRaises(ValueError):
                binding.Model(Path(__file__), Path(__file__))
            with patch.object(binding, 'pinned', side_effect=[b'', ValueError('bad EX')]):
                with self.assertRaisesRegex(ValueError, 'bad EX'):
                    binding.Model(Path(__file__), Path(__file__))
            scatter.assert_not_called()
