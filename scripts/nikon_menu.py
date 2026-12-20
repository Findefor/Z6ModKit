"""Extract a Z6 II menu catalogue from supplied local Nikon HTML. No network."""
import argparse
from dataclasses import dataclass, field
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import quote

ORIGIN = "https://onlinemanual.nikonimglib.com/z7II_z6II/"
GROUPS = ("playback", "photo", "movie", "custom", "setup", "retouch", "my")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "param", "source", "track", "wbr"}
HEAD = {"h1", "h2", "h3", "h4", "h5", "h6"}
MODEL = re.compile(r"(?:[ZЗ]\s*)?([67])\s*(?:II|Ⅱ)\s*:", re.I)
OTHER_MODEL = re.compile(r"(?:Z|З)\s*7\s*(?:II|Ⅱ)", re.I)
Z7_ONLY = re.compile(
    r"\(\s*(?:только\s+[ZЗ]\s*7\s*(?:II|Ⅱ)|[ZЗ]\s*7\s*(?:II|Ⅱ)\s+only)\s*\)", re.I
)
ISO_BY_MODE = re.compile(
    r"^b\s*:\s*(Auto|Авто)\s+[PП]\s*,\s*[SС]\s*,\s*[AА]\s*,\s*[MМ]\s*:\s*(\d+)$", re.I
)
IMAGE_AREA_PAGES = {
    "09_menu_guide_03_06.html", "09_menu_guide_05_d07.html",
    "psm_choose_image_area_62.html", "csmd_limit_selectable_image_area_150.html",
}
Z6_EXCLUDED_IMAGE_AREA = re.compile(r"^5\s*:\s*4(?:\s*\([^)]*\))?$")
EMPTY = {"", "—", "–", "-", "―"}


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    def nodes(self, *tags):
        for child in self.children:
            if isinstance(child, Node):
                if not tags or child.tag in tags:
                    yield child
                yield from child.nodes(*tags)

    def raw(self, stop=()):
        return "".join(
            c if isinstance(c, str) else (
                "" if c.tag in stop else "\n" if c.tag == "br" else c.raw(stop)
            ) for c in self.children
        )

    def text(self, stop=()):
        return " ".join(self.raw(stop).split())

    def has(self, classname):
        return classname in self.attrs.get("class", "").split()


class Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = [Node("")]
        self.root = self.stack[0]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if tag not in VOID:
            for i in range(len(self.stack) - 1, 0, -1):
                if self.stack[i].tag == tag:
                    del self.stack[i:]
                    break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse(text):
    tree = Tree()
    tree.feed(text)
    tree.close()
    return tree.root


def url(locale, page, anchor=""):
    return f"{ORIGIN}{locale}/{page}" + (f"#{quote(anchor)}" if anchor else "")


def model_value(value):
    """Model-labelled alternatives are not interchangeable."""
    matches = list(MODEL.finditer(value))
    if matches:
        for i, match in enumerate(matches):
            if match[1] == "6":
                end = matches[i + 1].start() if i + 1 < len(matches) else len(value)
                value = value[match.end():end].strip(" ;,")
                break
        else:
            return None
    if OTHER_MODEL.search(value):
        return None
    return None if value in EMPTY else value


def short_label(value):
    return value.strip("[] ").strip() if value and len(value) <= 100 else None


def key(value):
    return re.sub(r"[^\w]+", " ", value.casefold()).strip()


def table_rows(table):
    for body in table.nodes("tbody"):
        for row in body.nodes("tr"):
            yield [c for c in row.children if isinstance(c, Node) and c.tag == "td"]


def english_defaults(root, page):
    """Preserve depth and row coordinates instead of guessing undocumented defaults."""
    headings = dict(zip(("playback_menu_defaults", "photo_shooting_menu_defaults",
                         "movie_shooting_menu_defaults", "custom_settings_menu_defaults",
                         "setup_menu_defaults"), GROUPS[:5]))
    group = None
    entries = []
    for node in root.nodes("h2", "table"):
        if node.tag == "h2":
            anchor = node.attrs.get("id")
            group = headings.get(anchor)
        elif group:
            header = next(node.nodes("thead"), None)
            width = (sum(int(c.attrs.get("colspan", 1)) for c in header.nodes("th"))
                     if header else 0)
            if width < 2:
                raise ValueError(f"{page}#{anchor}: missing defaults table header")
            path = []
            remaining = {}
            code = None
            for number, cells in enumerate(table_rows(node), 1):
                column = 0
                labels = []
                applies_to = None
                spans = {}
                default = None
                for cell in cells:
                    while column in remaining:
                        column += 1
                    span = int(cell.attrs.get("colspan", 1))
                    rowspan = int(cell.attrs.get("rowspan", 1))
                    spans.update({i: rowspan - 1 for i in range(column, column + span)
                                  if rowspan > 1})
                    label = cell.text()
                    if column == width - 1:
                        default = cell
                    elif label:
                        labels.append((column, label))
                    column += span
                for col, label in labels:
                    if group == "custom" and col == 0:
                        if re.fullmatch(r"[a-g]\d+", label):
                            code = label
                            path = []
                            continue
                        code = None
                    if Z7_ONLY.search(label):
                        applies_to = "Z7 II only"
                        label = Z7_ONLY.sub("", label).rstrip()
                    name = short_label(label)
                    if name:
                        path = [(position, parent) for position, parent in path if position < col]
                        path.append((col, name))
                remaining = {i: count - 1 for i, count in remaining.items() if count > 1}
                remaining.update(spans)
                if not path or not labels:
                    continue
                value = model_value(default.text()) if default else None
                glyphs = [n.attrs.get("class", "") for n in default.nodes("span")
                          if n.has("e__font")] if default else []
                record = {"group": group, "path": [name for _, name in path], "default": value,
                          "row": number, "source": url("en", page, anchor)}
                if glyphs:
                    record.update(default=None, glyph=value, glyph_classes=glyphs)
                if applies_to:
                    record.update(default=None, applies_to=applies_to)
                if code:
                    record["legacy_code"] = code
                entries.append(record)
            group = None
    return entries


def russian_defaults(main, page, group):
    entries = []

    def walk(node, path, inherited_code=None):
        for child in node.children:
            if not isinstance(child, Node) or child.tag in {"nav", "ol"}:
                continue
            if child.tag != "li":
                walk(child, path, inherited_code)
                continue
            raw = child.text(stop=("ul", "ol", "sup"))
            applies_to = "Z7 II only" if Z7_ONLY.search(raw) else None
            if applies_to:
                raw = Z7_ONLY.sub("", raw).strip()
            match = re.match(r"^(?:(\w\d+)\s*:?\s*)?\[\s*([^\]]+)\s*\]\s*:?\s*(.*)$", raw)
            if match and short_label(match[2]):
                code, label, value = match.groups()
                label = label.strip()
                nested = [n.text() for n in child.nodes("li")]
                if not value and nested:
                    joined = " ".join(nested)
                    if all(MODEL.match(n) for n in nested) or (
                            label == "Чувствительность ISO" and ISO_BY_MODE.fullmatch(joined)):
                        value = joined
                record = {"group": group, "path": path + [label], "row": len(entries) + 1,
                          "default": model_value(value), "source": url("ru", page)}
                glyphs = [n.attrs.get("class", "") for n in child.nodes("span") if glyph(n)]
                if glyphs and re.match(r"^(?:[A-Z](?:$|\s)|[bj]\s*:)", value):
                    record.update(default=None, glyph=value, glyph_classes=glyphs[:1])
                if applies_to:
                    record.update(default=None, applies_to=applies_to)
                code = code or inherited_code
                if code:
                    record["legacy_code"] = code
                entries.append(record)
                walk(child, record["path"], code)
            else:
                walk(child, path, inherited_code)
    walk(main, [])
    return entries


def english_body(root):
    return next((n for n in root.nodes("div")
                 if n.has("e__function") or n.has("e__section")), None)


def title(root):
    return next(root.nodes("h1"), None)


def glyph(node):
    return node.has("e__font") or node.attrs.get("class", "").startswith("z19jaicn")


def cell_labels(cell, locale):
    # Nikon icon fonts contain Latin codepoints unrelated to their visual meaning.
    markers = [n.text() for n in cell.nodes("span") if n.has("e__camera_menu")]
    if locale == "ru" and not markers:
        markers = [n.text() for n in cell.nodes("strong")]
    if markers:
        return markers
    if any(glyph(n) for n in cell.nodes("span")):
        return []
    return [cell.text(stop=("sup",))]


def explicit_choice_list(paragraph):
    """Match only a sentence-initial, contiguous choose-from bracket list."""
    start = re.match(r"^(?:Choose from|Select from|Выберите из|Выберите один из) ",
                     paragraph.text(), re.I)
    if not start:
        return []
    rest = paragraph.text()[start.end():]
    match = re.match(r"^\[ *[^\]]+? *\](?: *(?:,|and|or|и|или|, and|, or) *"
                     r"\[ *[^\]]+? *\])+(?=\.|$)", rest, re.I)
    return re.findall(r"\[ *([^\]]+?) *\]", match[0]) if match else []


def option_rows(table):
    """Expand logical columns. A merged label must never pull in its description."""
    for body in table.children:
        if not isinstance(body, Node) or body.tag != 'tbody':
            continue
        spans = {}
        for row in body.children:
            if not isinstance(row, Node) or row.tag != 'tr':
                continue
            cells = {column: cell for column, (n, cell) in spans.items()}
            spans = {column: (n-1, cell) for column, (n, cell) in spans.items() if n > 1}
            column = 0
            for cell in row.children:
                if not isinstance(cell, Node) or cell.tag not in ('td','th'):
                    continue
                while column in cells:
                    column += 1
                width = int(cell.attrs.get('colspan', 1))
                height = int(cell.attrs.get('rowspan', 1))
                if not (1 <= width <= 128 and 1 <= height <= 4096):
                    raise ValueError('invalid option table span')
                for pos in range(column, column+width):
                    if pos in cells:
                        raise ValueError('overlapping option cells')
                    cells[pos] = cell
                    if height > 1:
                        spans[pos] = (height-1, cell)
                column += width
            if cells:
                yield [cells[i] for i in range(max(cells)+1)]


def options(body, locale, page, start=""):
    """Read explicit option labels, not icon codepoints or prose examples."""
    header_names = {"option", "options", "setting", "вариант", "опция", "параметр", "варианты"}
    anchor = start
    hits = []
    format_sentence = {
        ("en", "09_menu_guide_04_07.html"): r"Record movies in (MOV) or (MP4) format\.",
        ("ru", "msm_movie_file_type_100.html"): r"Записывайте фильмы в формате (MOV) или (MP4)\.",
    }.get((locale, page))

    def add(labels):
        for label in labels:
            name = short_label(label)
            if not name or OTHER_MODEL.search(label):
                continue
            if page in IMAGE_AREA_PAGES and Z6_EXCLUDED_IMAGE_AREA.fullmatch(name):
                continue
            hits.append({"label": name, "source": url(locale, page, anchor)})

    for node in body.nodes(*HEAD, "table", "p"):
        if node.tag in HEAD:
            locality_anchor = next((a.attrs["id"] for a in node.nodes("a")
                                    if a.attrs.get("id")), None)
            anchor = node.attrs.get("id") or locality_anchor or anchor
            continue
        if node.tag == "p":
            add(explicit_choice_list(node))
            # These two matched first-party sentences explicitly name the
            # file-type choices; codec examples do not supply them.
            if format_sentence:
                match = re.fullmatch(format_sentence, node.text())
                if match:
                    add(match.groups())
            continue
        header = next(node.nodes("thead"), None)
        if header is None:
            continue
        first = next(header.nodes("tr"), None)
        if first is None:
            continue
        cells = [c for c in first.children if isinstance(c, Node) and c.tag == "th"]
        spans = [int(c.attrs.get("colspan", 1)) for c in cells]
        eligible = [i for i, c in enumerate(cells)
                    if key(c.text(stop=("sup",))) in header_names]
        if len(eligible) != 1:
            continue
        index = eligible[0]
        left = sum(spans[:index])
        width = spans[index]
        trailing = sum(spans[index + 1:])
        if not trailing:
            continue
        for row in option_rows(node):
            # Some tables omit colspan on Option, despite providing a separate
            # icon column. Trust a repeated extra leading cell only if glyph-only.
            extra = len(row) - sum(spans)
            if extra == 1 and width == 1 and left < len(row):
                icon = row[left]
                if not cell_labels(icon, locale) and row[left + 1:left + 2]:
                    add(cell_labels(row[left + 1], locale))
                    continue
            if len(row) != sum(spans) or row[left + width - 1] is row[left + width]:
                continue
            for cell in row[left:left + width]:
                add(cell_labels(cell, locale))
    return list({(h["source"], h["label"]): h for h in hits}.values())


def chapters(index, prefix):
    return sorted({a.attrs["href"].split("#")[0] for a in index.nodes("a")
                   if re.fullmatch(prefix, a.attrs.get("href", "").split("#")[0])})


def links(body, locale):
    pattern = (r"(?:07_the_i_menu|09_menu_guide|11_connecting_to_computers).*\.html(?:#[\w.-]+)?"
               if locale == "en" else r"[\w-]+_\d+\.html(?:#[\w.-]+)?")
    return sorted({url(locale, a.attrs["href"]) for a in body.nodes("a")
                   if re.fullmatch(pattern, a.attrs.get("href", ""))
                   and (locale != "ru" or a.has("cross-reference"))})


def settings(root, locale, page, group):
    heading = title(root)
    body = (english_body(root) if locale == "en"
            else next(root.nodes("main"), None))
    if heading is None or body is None or not short_label(heading.text()):
        raise ValueError(f"{locale}/{page}: missing setting title or body")
    anchor = heading.attrs.get("id", "")
    return {
        "id": f"{locale}.{page.removesuffix('.html')}",
        "group": group, "label": heading.text(),
        "source": url(locale, page, anchor),
        "option_tokens": options(body, locale, page, anchor) or None,
        "parameter_refs": links(body, locale),
    }



# Stable identities rather than numeric positions. Only encode documented
# additions/defaults; an unmentioned value does not inherit "Off".
MENU_CHANGES = (
    ("C1.30", "voice_memo_options", "setup.voice_memo_options", None, None),
    ("C1.30", "hue_and_brightness_settings_for_portraits",
     "photo.portrait_impression_balance", None, "Off"),
    ("C1.30", "hue_and_brightness_settings_for_portraits",
     "movie.portrait_impression_balance", None, "Off"),
    ("C1.40", "new_custom_setting_f9_focus_ring_rotation_range",
     "custom.focus_ring_rotation_range", "f9", None),
    ("C1.40", "new_custom_setting_f10_switch_focus_control_ring_roles",
     "custom.switch_focus_control_ring_roles", "f10", None),
    ("C1.40", "the_setup_menu_wireless_remote_ml-l7_options_item",
     "setup.wireless_remote_ml_l7", None, None),
    ("C1.50", "new_usb_option", "setup.usb", None, None),
    ("C1.60", "new_custom_setting_d10_warm_display_colors",
     "custom.warm_display_colors", "d10", None),
    ("C1.60", "new_custom_setting_d11_image_frame", "custom.image_frame", "d11", None),
    ("C1.60", "new_custom_setting_g7_red_rec_frame_indicator",
     "custom.red_rec_frame_indicator", "g7", None),
    ("C1.60", "new_option_for_the_setup_menu_finder_display_size_photo_lv",
     "setup.finder_display_size_photo_lv", None, None),
    ("C1.70", "new_custom_setting_f11_power_zoom_pz_button_options",
     "custom.photo_power_zoom_pz", "f11", None),
    ("C1.70", "new_custom_setting_g6_power_zoom_pz_button_options",
     "custom.movie_power_zoom_pz", "g6", None),
    ("C1.70", "new_setup_menu_item_save_zoom_position_pz_lenses",
     "setup.save_zoom_position_pz", None, None),
    ("C1.30", "voice_memo_options",
     "setup.voice_memo.recording_control", None, "Press and hold"),
)


def firmware_overlay(annex):
    additions = []
    for version, section, identity, code, default in MENU_CHANGES:
        if version not in annex:
            continue
        if section not in annex[version]["sections"]:
            raise ValueError(f"{version}: missing expected Nikon annex section {section}")
        additions.append({"introduced": version, "id": identity,
                          "code_at_introduction": code, "documented_default": default,
                          "source": f"{annex[version]['source']}#{section}"})
    return additions



def frame_modes(root):
    """Frame-size tokens and qualifiers from Nikon's dedicated EN table."""
    source = url("en", "07_the_i_menu_03.html", "frame_size_rate")
    page = english_body(root)
    if page is None:
        raise ValueError("movie i menu: missing body")
    tables = list(page.nodes("h3", "table"))
    anchor = None
    for node in tables:
        if node.tag == "h3":
            anchor = node.attrs.get("id")
        elif anchor == "frame_size_rate":
            modes = []
            for row in table_rows(node):
                for cell in row[:2]:
                    match = re.fullmatch(r"(\d+)×(\d+); (\d+)p(?: ×(\d+) \(slow-motion\))?",
                                         cell.text(stop=("sup",)).strip("[] "))
                    if not match:
                        continue
                    width, height, fps = (int(n) for n in match.groups()[:3])
                    modes.append({"width": width, "height": height, "nominal_fps": fps,
                                  "slow_factor": int(match[4]) if match[4] else None,
                                  "table_notes": [int(n) for note in cell.nodes("sup")
                                                  for n in re.findall(r"\d+", note.text())]})
            if modes:
                return {"source": source, "rows": modes, "guard_review_required": True}
    raise ValueError("movie i menu: missing frame size/rate rows")


# Nikon's Russian chapter headings and localized option labels are not always
# verbatim matches. These pairs were checked by target page ID and subject.
RU_LABEL_ALIASES = {
    "playback": {
        "Просмотр изображения": "pbm_image_review_48",
        "Показать после серии": "pbm_after_burst_show_50",
        "Повернуть вверх": "pbm_rotate_tall_51",
    },
    "photo": {
        "Сброс меню фотосъемки": "psm_reset_photo_shooting_menu_57",
        "Именование файла": "psm_file_naming_59",
        "Выбрать область изображения": "psm_choose_image_area_62",
        "Шумоподавление при высоком ISO": "psm_high_iso_nr_73",
        "Замер": "psm_metering_78",
        "Подавление вибраций": "psm_vibration_reduction_84",
        "Автобрекетинг": "psm_auto_bracketing_85",
        "Мультиэкспозиция": "psm_multiple_exposure_86",
        "Интервальная съемка по таймеру": "psm_interval_timer_shooting_88",
        "Бесшумная фотосъемка": "psm_silent_photography_91",
    },
    "movie": {
        "Именование файла": "msm_file_naming_95",
        "Назначение": "msm_destination_96",
        "Выбрать область изображения": "msm_choose_image_area_97",
        "Качество видео": "msm_movie_quality_99",
        "Шумоподавление при высоком ISO": "msm_high_iso_nr_106",
        "Подавление мерцания": "msm_flicker_reduction_110",
        "Замер": "msm_metering_111",
        "Подавление вибрации": "msm_vibration_reduction_114",
        "Подавление шума ветра": "msm_wind_noise_reduction_119",
    },
    "custom": {
        "Сброс пользовательских настроек": "csm_reset_custom_settings_124",
    },
    "setup": {
        "Сброс настроек пользователя": "sum_reset_user_settings_183",
        "Ограничение выбора режима монитора": "sum_limit_monitor_mode_selection_191",
        "Параметры тонкой настройки автофокусировки": "sum_af_fine-tuning_options_193",
        "Очистка датчика изображения": "sum_clean_image_sensor_196",
        "Исходное фото для удаления пыли": "sum_image_dust_off_ref_photo_197",
        "Картирование пикселей": "sum_pixel_mapping_198",
        "Параметры беспроводного дистанционного управления (WR)": "sum_wireless_remote_wr_options_205",
        "Назначить кнопку Fn на пульте дистанционного управления (WR)": "sum_assign_remote_wr_fn_button_206",
        "Режим полета": "sum_airplane_mode_207",
        "Знак соответствия": "sum_conformity_marking_211",
        "Подача питания USB": "sum_usb_power_delivery_213",
        "Блокировка разблокировки пустого слота": "sum_slot_empty_release_lock_215",
    },
}


def attach_default_settings(defaults, records, locale):
    catalogue_ids = {}
    code_ids = {}
    live_ids = {record["id"] for record in records}
    for record in records:
        label = record["label"]
        code = re.match(r"^([a-g]\d+)\s*:\s*", label, re.I)
        if code and record["group"] == "custom":
            code_ids.setdefault(code[1].casefold(), []).append(record["id"])
            label = label[code.end():]
        catalogue_ids.setdefault((record["group"], key(label)), []).append(record["id"])
    for entry in defaults:
        group, label = entry["group"], entry["path"][0]
        if "legacy_code" in entry:
            candidates = code_ids.get(entry["legacy_code"].casefold(), [])
        else:
            candidates = catalogue_ids.get((group, key(label)), [])
            if not candidates and locale == "ru":
                alias = RU_LABEL_ALIASES.get(group, {}).get(label)
                if alias and ("ru." + alias) in live_ids:
                    candidates = ["ru." + alias]
        entry["setting"] = candidates[0] if len(candidates) == 1 else None


# Nikon explicitly documents M/U as select/deselect in these sections.
# Do not convert an icon in another context just because its encoding matches.
CHECKBOX_LEGEND = {
    "en.09_menu_guide_02_03",
    "en.09_menu_guide_03_34",
    "en.09_menu_guide_05_a07",
    "en.09_menu_guide_05_d07",
    "en.09_menu_guide_05_f05",
    "en.09_menu_guide_06_11",
    "ru.pbm_playback_display_options_46",
    "ru.psm_focus_shift_shooting_90",
    "ru.csma_limit_af-area_mode_selection_131",
    "ru.csmd_limit_selectable_image_area_150",
    "ru.csmf_customize_command_dials_167",
    "ru.sum_limit_monitor_mode_selection_191",
}


def normalize_defaults(defaults, records, locale):
    by_id = {r["id"]: r for r in records}
    for entry in defaults:
        ident = entry["setting"]
        path = entry["path"]
        if entry.get("applies_to") == "Z7 II only":
            continue
        raw = entry.get("glyph") or entry.get("default") or ""
        if ident in {"en.09_menu_guide_03_10", "ru.psm_iso_sensitivity_settings_66"}:
            match = ISO_BY_MODE.fullmatch(raw)
            if match:
                entry["default"] = None
                entry["default_by_mode"] = {
                    "auto": "auto",
                    **{mode: int(match[2]) for mode in ("P", "S", "A", "M")},
                }
        elif ident in {"en.09_menu_guide_03_11", "ru.psm_white_balance_67"} and len(path) == 1:
            text = re.fullmatch(r"j\s*:\s*(Keep overall atmosphere|Сохранение общей атмосферы)\.?", raw)
            if text:
                entry.update(default=text[1], normalized_default="auto.keep_overall_atmosphere",
                             interpretation_source=(
                                 url("en", "07_the_i_menu_02.html", "photo_white_balance")
                                 if locale == "en" else url("ru", "white_balance_22.html")
                             ))
        elif ident in CHECKBOX_LEGEND and entry.get("glyph") in {"M", "U"}:
            icon = "name__ICN2_com" if locale == "en" else "z19jaicn2"
            if icon in " ".join(entry.get("glyph_classes", [])):
                entry.update(default=entry["glyph"] == "M",
                             interpretation_source=by_id[ident]["source"])

def snapshot(root):
    records, defaults, missing, firmware = {}, {}, [], {}
    video_modes = None
    for locale in ("en", "ru"):
        directory = root / locale
        cache = {}

        def read(page):
            if page not in cache:
                path = directory / page
                cache[page] = parse(path.read_text(encoding="utf-8-sig")) if path.is_file() else None
                if cache[page] is None:
                    missing.append(f"{locale}/{page}")
            return cache[page]

        index = read("index.html")
        if index is None:
            continue
        records[locale], defaults[locale] = [], []
        if locale == "en":
            base = read("09_menu_guide_01.html")
            if base is not None:
                defaults[locale] = english_defaults(base, "09_menu_guide_01.html")
            video = read("07_the_i_menu_03.html")
            if video is not None:
                video_modes = frame_modes(video)
            for number, group in enumerate(GROUPS, 2):
                chapter_page = f"09_menu_guide_{number:02d}.html"
                chapter = read(chapter_page)
                if chapter is None:
                    continue
                if group == "my":
                    body = english_body(chapter)
                    if body is None:
                        raise ValueError(f"en/{chapter_page}: missing menu body")
                    for heading in body.nodes("h2"):
                        records[locale].append({"id": f"{locale}.{heading.attrs.get('id', chapter_page)}",
                            "group": group, "label": heading.text(),
                            "source": url(locale, chapter_page, heading.attrs.get("id", "")),
                            "option_tokens": None, "parameter_refs": []})
                    continue
                pages = chapters(chapter, rf"09_menu_guide_{number:02d}_[a-z]?\d{{2}}\.html")
                if not pages:
                    raise ValueError(f"en/{chapter_page}: missing links to settings")
                for page in pages:
                    contents = read(page)
                    if contents is not None:
                        records[locale].append(settings(contents, locale, page, group))
        else:
            pages = chapters(index, r"(?:pbm|psm|msm|csm[a-g]?|sum|rtm|mym)_[\w-]+_\d+\.html")
            group_prefix = dict(zip(("pbm", "psm", "msm", "csm", "sum", "rtm", "mym"),
                                    GROUPS))
            for page in pages:
                contents = read(page)
                if contents is None:
                    continue
                group = group_prefix[page.split("_", 1)[0][:3]]
                if "_about_" in page and group in GROUPS[:5]:
                    main = next(contents.nodes("main"), None)
                    if main is not None:
                        defaults[locale].extend(russian_defaults(main, page, group))
                if "_about_" not in page:
                    records[locale].append(settings(contents, locale, page, group))

        firmware[locale] = {}
        for step, build in enumerate(("1.30", "1.40", "1.50", "1.60", "1.70"), 2):
            page = (f"17_changes_made_via_firmware_updates_{step:02d}.html" if locale == "en"
                    else f"features_available_with_version_{build.replace('.', '')}_{282 + step}.html")
            contents = read(page)
            if contents is None:
                continue
            body = english_body(contents) if locale == "en" else next(contents.nodes("main"), None)
            if body is None:
                raise ValueError(f"{locale}/{page}: missing firmware body")
            firmware[locale]["C" + build] = {
                "source": url(locale, page),
                "sections": [n.attrs["id"] for n in body.nodes("h2", "h3")
                             if n.attrs.get("id")],
                "option_tokens": options(body, locale, page) or None,
            }
    for locale, entries in defaults.items():
        attach_default_settings(entries, records[locale], locale)
        normalize_defaults(entries, records[locale], locale)
    return {
        "schema": 1, "model": "Z6 II", "evidence": "documented",
        "scope": "Baseline manual and separate firmware annex observations; absence is unknown.",
        "default_revision": "baseline online guide, not asserted for C1.62 or C1.70 without annex review",
        "option_token_scope": "Explicit table labels and narrow choice sentences; not complete domains or evidence of joint availability.",
        "settings": records, "defaults": defaults, "firmware_annex": firmware,
        "movie_frame_size_rate": video_modes,
        "firmware_overlay": firmware_overlay(firmware.get("en", {})),
        "missing_pages": sorted(missing),
    }


def catalogue_json(value, depth=0):
    """Keep ordered rows readable without putting every scalar on its own line."""
    if isinstance(value, dict) and value and not {"label", "source"} <= value.keys():
        if not ({"default", "source"} <= value.keys()
                or {"introduced", "source"} <= value.keys()):
            lines = [json.dumps(k) + ": " + catalogue_json(v, depth + 1)
                     for k, v in sorted(value.items())]
            return indented("{", lines, "}", depth)
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return indented("[", [catalogue_json(v, depth + 1) for v in value], "]", depth)
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def indented(opening, lines, closing, depth):
    padding = "  " * depth
    return opening + "\n" + ",\n".join(padding + "  " + line for line in lines) + "\n" + padding + closing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Local directory containing en/ and ru/")
    parser.add_argument("--allow-incomplete", action="store_true", help="Export missing-page gaps")
    args = parser.parse_args()
    try:
        catalogue = snapshot(args.snapshot)
        if catalogue["missing_pages"] and not args.allow_incomplete:
            raise ValueError(f"missing pages ({len(catalogue['missing_pages'])}); first: "
                             f"{catalogue['missing_pages'][0]}")
        print(catalogue_json(catalogue))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
