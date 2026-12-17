import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nikon_menu as menu


class NikonMenu(unittest.TestCase):
    def test_description_is_never_an_option(self):
        for lang, header, label in [('en','Option','Off'), ('ru','Вариант','Выкл.')]:
            body = menu.parse(f"""<table><thead><tr><th colspan="2">{header}</th>
                <th>Description</th></tr></thead><tbody>
                <tr><th><span class="z19jaicn9">S</span></th><td>[First]</td>
                <td rowspan="2">Wrong sentence</td></tr>
                <tr><td colspan="2">[Second]</td></tr>
                <tr><td colspan="2">[{label}]</td><td>Also not a label</td></tr>
                </tbody></table>""")
            self.assertEqual([x['label'] for x in menu.options(body, lang, 'page.html')],
                             ['First','Second',label])


    def test_select_z6_only(self):
        self.assertEqual(menu.model_value("Z 7II: 25600 Z 6II: 51200"), "51200")
        self.assertEqual(menu.model_value("З 6II: 51200 З 7II: 25600"), "51200")
        self.assertIsNone(menu.model_value("Z 7II: 25600"))
        self.assertIsNone(menu.model_value("—"))

    def test_default_rowspan_includes_first_child_and_expires(self):
        document = """
            <h2 id="playback_menu_defaults">Defaults</h2>
            <table><thead><tr><th colspan="2">Option</th><th>Default</th></tr></thead>
            <tbody>
            <tr><td colspan="3">[ Parent ]</td></tr>
            <tr><td rowspan="2"></td><td>[ First ]</td><td>Off</td></tr>
            <tr><td>[ Second ]</td><td>On</td></tr>
            <tr><td colspan="2">[ Another ]</td><td>Auto</td></tr>
            </tbody></table>
        """
        rows = menu.english_defaults(menu.parse(document), "09_menu_guide_01.html")
        self.assertEqual([r["path"] for r in rows],
                         [["Parent"], ["Parent", "First"], ["Parent", "Second"], ["Another"]])
        self.assertEqual([r["default"] for r in rows], [None, "Off", "On", "Auto"])

    def test_russian_custom_code_and_nested_default(self):
        body = menu.parse("""<main><ul><li><p>a7 [<strong>Режим</strong>]</p><ul>
            <li>[<strong>Авто</strong>]: Вкл.</li>
            </ul></li></ul></main>""")
        parent, child = menu.russian_defaults(body, "custom.html", "custom")
        self.assertEqual(parent["legacy_code"], "a7")
        self.assertEqual(child["path"], ["Режим", "Авто"])
        self.assertEqual(child["default"], "Вкл.")

    def test_option_headings_provenance_and_example_negative_control(self):
        body = menu.parse("""<h3 id="advanced">Advanced</h3>
            <p>Example: <span class="e__camera_menu">Delete</span></p>
            <table><thead><tr><th>Option<sup>1</sup></th><th>Description</th></tr></thead>
            <tbody><tr><td><span class="e__font">X</span>
            [<span class="e__camera_menu">Working token</span>]</td>
            <td>Example <span class="e__camera_menu">Preview</span></td></tr></tbody></table>
            <table><thead><tr><th>Example</th><th>Result</th></tr></thead>
            <tbody><tr><td>Bad sample</td><td>600</td></tr></tbody></table>
        """)
        self.assertEqual(menu.options(body, "en", "page.html"), [
            {"label": "Working token", "source": menu.url("en", "page.html", "advanced")}
        ])

    def test_option_with_icon_colspan_and_missing_colspan(self):
        for colspan in (' colspan="2"', ""):
            with self.subTest(colspan=colspan):
                body = menu.parse(f"""<table><thead><tr>
                    <th{colspan}>Option</th><th>Description</th></tr></thead><tbody>
                    <tr><td><span class="e__font">Q</span></td>
                    <td>[<span class="e__camera_menu">Selected images</span>]</td>
                    <td>[<span class="e__camera_menu">Preview example</span>]</td></tr>
                    </tbody></table>""")
                self.assertEqual(menu.options(body, "en", "page.html"), [
                    {"label": "Selected images", "source": menu.url("en", "page.html")}
                ])

    def test_choice_sentences_exclude_later_example_and_restrict_formats_to_source(self):
        body = menu.parse("""<p>Choose from [ High quality ] and [ Normal ].
            For example, [ Preview ].</p><p>Record movies in MOV or MP4 format.</p>
            <p>For example, select [ Other ] and [ False ].</p>""")
        only_list = [r["label"] for r in menu.options(body, "en", "page.html")]
        formats = [r["label"] for r in menu.options(body, "en", "09_menu_guide_04_07.html")]
        self.assertEqual(only_list, ["High quality", "Normal"])
        self.assertEqual(formats, ["High quality", "Normal", "MOV", "MP4"])

    def test_legacy_code_links_duplicate_names_and_does_not_guess(self):
        entries = [
            {"group": "custom", "path": ["OK button", "Shooting mode"], "legacy_code": "f3"},
            {"group": "custom", "path": ["OK button", "Shooting mode"], "legacy_code": "g3"},
            {"group": "custom", "path": ["OK button"]},
        ]
        rows = [
            {"group": "custom", "label": "f3: OK Button", "id": "en.f3"},
            {"group": "custom", "label": "g3: OK Button", "id": "en.g3"},
        ]
        menu.attach_default_settings(entries, rows, "en")
        self.assertEqual([x["setting"] for x in entries], ["en.f3", "en.g3", None])

    def test_custom_blank_indent_without_rowspan_and_reset_boundary(self):
        doc = menu.parse("""<h2 id="custom_settings_menu_defaults">Defaults</h2>
            <table><thead><tr><th colspan="3">Option</th><th>Default</th></tr></thead><tbody>
            <tr><td colspan="3">Reset custom settings</td><td>—</td></tr>
            <tr><td rowspan="2">g4</td><td colspan="2">AF speed</td><td>0</td></tr>
            <tr><td></td><td>When to apply</td><td>Always</td></tr>
            <tr><td>g5</td><td colspan="2">AF tracking sensitivity</td><td>4</td></tr>
            </tbody></table>""")
        rows = menu.english_defaults(doc, "menu.html")
        self.assertEqual([r["path"] for r in rows], [
            ["Reset custom settings"], ["AF speed"], ["AF speed", "When to apply"],
            ["AF tracking sensitivity"],
        ])
        self.assertEqual([r.get("legacy_code") for r in rows], [None, "g4", "g4", "g5"])

    def test_z7_specific_image_area_is_preserved_as_exclusive_and_not_an_option(self):
        body = menu.parse("""<ul><li>d7 [Ограничение]<ul>
            <li>[5:4 (30×24)] (только Z 7II): <span class="z19jaicn2">M</span></li>
            </ul></li></ul>""")
        _, selected = menu.russian_defaults(body, "custom.html", "custom")
        self.assertEqual(selected["row"], 2)
        self.assertEqual(selected["applies_to"], "Z7 II only")
        self.assertIsNone(selected["default"])
        doc = menu.parse("""<table><thead><tr><th>Option</th><th>Description</th></tr></thead>
          <tbody><tr><td>[5:4 (30×24)]</td><td>Model qualifier omitted</td></tr>
          <tr><td>[FX]</td><td>Full frame</td></tr></tbody></table>""")
        tokens = menu.options(doc, "en", "09_menu_guide_05_d07.html")
        self.assertEqual([x["label"] for x in tokens], ["FX"])

    def test_iso_mode_alternatives_and_confirmed_checkbox_legend(self):
        body = menu.parse("""<ul><li>[Чувствительность ISO]<ul>
            <li><span class="z19jaicn1">b</span> : Авто</li>
            <li>П , С , А , М : 100</li></ul></li></ul>""")
        iso, = menu.russian_defaults(body, "photo.html", "photo")
        iso["setting"] = "ru.psm_iso_sensitivity_settings_66"
        documented = {"path": ["Option"], "setting": "ru.csma_limit_af-area_mode_selection_131",
                      "default": None, "glyph": "U", "glyph_classes": ["z19jaicn2"]}
        unknown = dict(documented, setting="ru.unknown")
        source = menu.url("ru", "csma_limit_af-area_mode_selection_131.html")
        menu.normalize_defaults([iso, documented, unknown],
            [{"id": documented["setting"], "source": source}], "ru")
        self.assertEqual(iso["default_by_mode"], {"auto": "auto", "P": 100, "S": 100,
                         "A": 100, "M": 100})
        self.assertIs(documented["default"], False)
        self.assertEqual(documented["interpretation_source"], source)
        self.assertIsNone(unknown["default"])

    def test_frame_rates_not_implicit_authorization(self):
        body = menu.parse("""<div class="e__section"><h3 id="frame_size_rate">Frame rates</h3>
            <table><tbody><tr><td>Badge</td><td>[1920×1080; 24p ×5 (slow-motion)]<sup>7, 8</sup></td>
            </tr></tbody></table></div>""")
        found = menu.frame_modes(body)
        self.assertTrue(found["guard_review_required"])
        self.assertEqual(found["rows"], [{"width": 1920, "height": 1080,
            "nominal_fps": 24, "slow_factor": 5, "table_notes": [7, 8]}])

    def test_cli_partial_is_explicit_and_never_looks_complete(self):
        with tempfile.TemporaryDirectory() as isolated:
            command = [sys.executable, menu.__file__, isolated]
            fail = subprocess.run(command, capture_output=True, check=False)
            self.assertEqual(fail.returncode, 2)
            self.assertEqual(fail.stdout, b"")
            partial = subprocess.check_output(command + ["--allow-incomplete"])
            self.assertEqual(json.loads(partial)["missing_pages"], ["en/index.html", "ru/index.html"])


if __name__ == "__main__":
    unittest.main()
