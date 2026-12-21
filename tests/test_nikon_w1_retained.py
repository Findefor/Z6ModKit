import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_nikon_w1_retained as retained


class RetainedTransitionTests(unittest.TestCase):
    def setUp(self):
        self.left = dict(result="target_wrote", enqueue=64, turn=176)
        self.right = dict(result="retained", enqueue=65, turn=177, word_class="misaligned",
                          writer_before_enqueue=True, earlier_avc_programs=0, writer_turn=67,
                          program_to_take_ns=93660408)

    def test_reject_inconsistent_retention(self):
        self.assertEqual(retained.classify(self.left, self.right), "missed_refresh")
        for field, substitute in (("word_class", "address_eligible"), ("writer_before_enqueue", False),
                                  ("earlier_avc_programs", 1), ("writer_turn", 177),
                                  ("program_to_take_ns", -1)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "retention witness"):
                retained.classify(self.left, dict(self.right, **{field: substitute}))

    def test_distinguish_completion_and_enqueue_order(self):
        right = dict(self.right, result="target_wrote", word_class="address_eligible")
        self.assertEqual(retained.classify(self.left, right), "consecutive_refresh")
        self.assertEqual(retained.classify(self.left, dict(right, turn=169)), "successful_completion_reversal")
        self.assertIsNone(retained.classify(self.left, dict(right, enqueue=63)))

    def test_address_branch(self):
        for word, expected in ((0xC2D0D501, "misaligned"), (0, "zero"),
                               (0x7FFFFF80, "outside_dram"), (0xEF5A6A00, "address_eligible")):
            with self.subTest(word=word):
                self.assertEqual(retained.model_word(word), expected)
        with self.assertRaisesRegex(ValueError, "stream-page"):
            retained.model_word(0x80000001)


class ShiftedPublicationTests(unittest.TestCase):
    def test_requires_full_shifted_publication_before_matching_payload(self):
        for samples, coded, decoded, syncs in ((81, 81, 81, 81), (78, 81, 81, 81),
                                               (78, 78, 78, 81), (78, 78, 78, 78),
                                               (81, 81, 80, 81), (81, 81, 81, 80)):
            with self.subTest(counts=(samples, coded, decoded, syncs)):
                rows = [{}] * samples
                media = dict(video=dict(samples=rows, sample_count=coded),
                             untrimmed=dict(decoded=decoded))
                nals = [(1, 'nal')] * syncs
                with patch.object(retained.w1.fidelity, 'publication', return_value=rows) as match:
                    if (samples, coded, decoded, syncs) == (81, 81, 81, 81):
                        self.assertIs(retained.shifted_publication(media, b'movie', {}, nals), rows)
                        match.assert_called_once_with(rows, b'movie', {}, nals)
                    else:
                        with self.assertRaisesRegex(ValueError, 'incomplete shifted AVC publication'):
                            retained.shifted_publication(media, b'movie', {}, nals)
                        match.assert_not_called()


if __name__ == "__main__":
    unittest.main()
