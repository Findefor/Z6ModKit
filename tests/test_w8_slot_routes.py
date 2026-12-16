"""Public controls for route evidence without any local firmware."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_slot_routes as routes


class SlotRoutesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads(routes.TRACE.read_text())

    def test_reference(self):
        for build, record in self.records.items():
            with self.subTest(build=build):
                routes.validate(record)

    def test_reject_crossed_inputs_and_packets(self):
        def flip_gpio(cases):
            cases['sd']['pin'][2] ^= routes.SD_MASK

        def reverse_queue(cases):
            cases['sd']['take'].reverse()

        def relabel_cf_as_sd(cases):
            cases['cf']['requests'][0][2] = 1

        def report_pci_for_sd_only(cases):
            cases['sd']['bus']['cfg'] = cases['cf']['bus']['cfg']

        for mutation in (flip_gpio, reverse_queue, relabel_cf_as_sd, report_pci_for_sd_only):
            with self.subTest(mutation=mutation.__name__):
                self.reject(mutation)

    def test_reject_incomplete_or_fabricated_sd_completion(self):
        def fake_transport(cases):
            cases['sd']['transport'][-1] = 1

        def remove_observed_call(cases):
            cases['sd']['sd_send'] = None

        def add_success_callback(cases):
            cases['sd']['callbacks'].append(cases['neither']['callbacks'][1])

        def skip_cf_turn_in_both_present(cases):
            cases['both']['turns'].pop(1)

        def hide_prior_slot0_callback(cases):
            cases['both']['before_sd'][1].clear()

        for mutation in (fake_transport, remove_observed_call, add_success_callback,
                         hide_prior_slot0_callback,
                         skip_cf_turn_in_both_present):
            with self.subTest(mutation=mutation.__name__):
                self.reject(mutation)

    def reject(self, mutate):
        record = deepcopy(self.records['C1.70'])
        mutate(record['cases'])
        with self.assertRaises(AssertionError):
            routes.validate(record)
