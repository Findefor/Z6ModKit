from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_profile import validate_profile


class OrdinaryProfileTest(unittest.TestCase):
    def test_requires_ordinary_record_and_current_values(self):
        baseline = dict(preset_name='STANDARD', preset_id=1, preset_pointer=0x119ef678,
                        converted=[140, 136, 132])
        validate_profile('C1.70', 'STANDARD', True, baseline)
        for label, change in (
                ('null record', {'preset_pointer': 0}),
                ('N-Log Standard carrier', {'preset_pointer': 0x119ee338}),
                ('N-Log override values', {'converted': [128, 128, 128]}),
                ('zero id', {'preset_id': 0}),
                ('other build', {'preset_pointer': 0x119d6d28})):
            with self.subTest(label=label), self.assertRaises(ValueError):
                validate_profile('C1.70', 'STANDARD', True, dict(baseline, **change))

    def test_saved_choice_without_record_is_not_standard(self):
        missing = dict(preset_name=None, preset_id=0, preset_pointer=0, converted=None)
        validate_profile('C1.62', 'STANDARD', False, missing)
        with self.assertRaisesRegex(ValueError, 'name'):
            validate_profile('C1.62', 'STANDARD', True, missing)


if __name__ == '__main__':
    unittest.main()
