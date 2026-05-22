#!/usr/bin/env python3
import argparse
import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


MONTH_MAP = {
    "JANUARY": "JAN",
    "FEBRUARY": "FEB",
    "MARCH": "MAR",
    "APRIL": "APR",
    "MAY": "MAY",
    "JUNE": "JUN",
    "JULY": "JUL",
    "AUGUST": "AUG",
    "SEPTEMBER": "SEP",
    "OCTOBER": "OCT",
    "NOVEMBER": "NOV",
    "DECEMBER": "DEC",
    "JAN": "JAN",
    "FEB": "FEB",
    "MAR": "MAR",
    "APR": "APR",
    "JUN": "JUN",
    "JUL": "JUL",
    "AUG": "AUG",
    "SEP": "SEP",
    "OCT": "OCT",
    "NOV": "NOV",
    "DEC": "DEC",
}


@dataclass
class Event:
    date: str = ""
    place: str = ""
    source_ids: List[int] = field(default_factory=list)


@dataclass
class Person:
    person_id: int
    name: str = ""
    sex: str = ""
    events: Dict[str, Event] = field(default_factory=dict)
    occu: str = ""
    namr: str = ""
    note: str = ""
    fams: Set[str] = field(default_factory=set)
    famc: Optional[str] = None


@dataclass
class Family:
    key: str
    husb: Optional[int] = None
    wife: Optional[int] = None
    children: Set[int] = field(default_factory=set)
    marr_date: str = ""


@dataclass
class Source:
    source_id: int
    title: str
    text_lines: List[str] = field(default_factory=list)


class SourceRegistry:
    def __init__(self) -> None:
        self.sources: Dict[int, Source] = {}
        self.title_to_id: Dict[str, int] = {}
        self.next_id = 1

    def _norm(self, text: str) -> str:
        return re.sub(r"\s+", " ", text).strip().lower()

    def add_fixed(self, source_id: int, title: str, text_lines: Optional[List[str]] = None) -> None:
        title = clean_text(title)
        if not title:
            title = f"Source {source_id}"
        existing = self.sources.get(source_id)
        if existing:
            # Prefer reference GED title if preloaded; fill missing text from HTML.
            if not existing.text_lines and text_lines:
                existing.text_lines = list(text_lines)
            self.title_to_id[self._norm(existing.title)] = source_id
        else:
            self.sources[source_id] = Source(source_id=source_id, title=title, text_lines=text_lines or [])
            self.title_to_id[self._norm(title)] = source_id
        if source_id >= self.next_id:
            self.next_id = source_id + 1

    def get_or_create(self, title: str) -> int:
        title = clean_text(title)
        if not title or title == "-":
            return 0

        key = self._norm(title)
        existing = self.title_to_id.get(key)
        if existing:
            return existing

        while self.next_id in self.sources:
            self.next_id += 1

        source_id = self.next_id
        self.sources[source_id] = Source(source_id=source_id, title=title)
        self.title_to_id[key] = source_id
        self.next_id += 1
        return source_id


def parse_reference_sources(reference_ged: Path, source_registry: SourceRegistry) -> None:
    lines = reference_ged.read_text(encoding="latin-1", errors="ignore").splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"0 @S(\d+)@ SOUR", lines[i])
        if not m:
            i += 1
            continue

        source_id = int(m.group(1))
        i += 1
        title = ""
        text_lines: List[str] = []
        in_text = False

        while i < len(lines) and not lines[i].startswith("0 "):
            line = lines[i]
            if line.startswith("1 TITL "):
                title = line[7:].strip()
                in_text = False
            elif line.startswith("1 TEXT "):
                text_lines = [line[7:].rstrip()]
                in_text = True
            elif in_text and line.startswith("2 CONT "):
                text_lines.append(line[7:].rstrip())
            else:
                in_text = False
            i += 1

        source_registry.add_fixed(source_id, title, text_lines)


def clean_text(value: str) -> str:
    value = value.replace("\r", "")
    value = re.sub(r"(?i)<br\s*/?>", "\n", value)
    value = re.sub(r"(?is)<script.*?</script>", "", value)
    value = re.sub(r"(?is)<style.*?</style>", "", value)
    value = re.sub(r"(?is)<[^>]+>", "", value)
    value = html.unescape(value)
    value = value.replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in value.split("\n")]
    return "\n".join(lines).strip()


def normalize_date(date_text: str) -> str:
    date_text = clean_text(date_text)
    if not date_text or date_text == "-":
        return ""

    parts = date_text.split()
    out: List[str] = []
    for part in parts:
        up = part.upper().strip(".,")
        out.append(MONTH_MAP.get(up, up))
    return " ".join(out)


def parse_person_ref(href_fragment: str) -> Optional[int]:
    m = re.search(r"per(\d+)\.htm#(\d+)", href_fragment, re.IGNORECASE)
    if not m:
        return None
    file_num = int(m.group(1))
    anchor_num = int(m.group(2))
    return (file_num - 1) * 50 + anchor_num + 1


def format_name_for_ged(display_name: str) -> str:
    display_name = clean_text(display_name)
    if not display_name:
        return "Unknown//"
    if "/" in display_name:
        return display_name

    parts = display_name.split()
    if len(parts) == 1:
        return f"{parts[0]}//"
    surname = parts[-1]
    given = " ".join(parts[:-1])
    return f"{given}/{surname}/"


def split_note_lines(note: str) -> List[str]:
    note = clean_text(note)
    if not note:
        return []
    return [ln.strip() for ln in note.split("\n")]


def parse_com_sources(html_dir: Path, source_registry: SourceRegistry) -> None:
    for com_path in sorted(html_dir.glob("com*.htm")):
        m = re.match(r"com(\d+)\.htm", com_path.name, re.IGNORECASE)
        if not m:
            continue
        source_id = int(m.group(1))
        raw = com_path.read_text(encoding="latin-1", errors="ignore")

        title_match = re.search(r"(?is)<title>(.*?)</title>", raw)
        title = clean_text(title_match.group(1)) if title_match else f"Source {source_id}"

        body_match = re.search(r"(?is)<table[^>]*bgcolor=\"#d8d8d8\"[^>]*>\s*<tr><td[^>]*>(.*?)</td></tr>\s*</table>", raw)
        text_lines: List[str] = []
        if body_match:
            text_blob = clean_text(body_match.group(1))
            if text_blob:
                text_lines = text_blob.split("\n")

        source_registry.add_fixed(source_id, title, text_lines)


def ensure_person(persons: Dict[int, Person], person_id: int) -> Person:
    if person_id not in persons:
        persons[person_id] = Person(person_id=person_id)
    return persons[person_id]


def sex_from_color(color: str) -> str:
    color = color.strip().upper()
    if color == "#DFDFFF":
        return "M"
    if color == "#FFE1E1":
        return "F"
    return ""


def parse_people_and_families(html_dir: Path, source_registry: SourceRegistry) -> Tuple[Dict[int, Person], Dict[str, Family]]:
    persons: Dict[int, Person] = {}
    families: Dict[str, Family] = {}

    def get_or_create_family_key(spouse_a: Optional[int], spouse_b: Optional[int]) -> str:
        ids = sorted([x for x in [spouse_a, spouse_b] if x])
        if len(ids) == 2:
            return f"pair:{ids[0]}:{ids[1]}"
        if len(ids) == 1:
            return f"single:{ids[0]}"
        return "single:0"

    def get_or_create_family(spouse_a: Optional[int], spouse_b: Optional[int]) -> Family:
        key = get_or_create_family_key(spouse_a, spouse_b)
        if key not in families:
            families[key] = Family(key=key)

        fam = families[key]

        ids = [x for x in [spouse_a, spouse_b] if x]
        if len(ids) == 2:
            p1 = persons.get(ids[0])
            p2 = persons.get(ids[1])
            sex1 = p1.sex if p1 else ""
            sex2 = p2.sex if p2 else ""

            if sex1 == "M" or sex2 == "F":
                fam.husb = ids[0]
                fam.wife = ids[1]
            elif sex2 == "M" or sex1 == "F":
                fam.husb = ids[1]
                fam.wife = ids[0]
            else:
                fam.husb = min(ids)
                fam.wife = max(ids)
        elif len(ids) == 1:
            p = persons.get(ids[0])
            if p and p.sex == "F":
                fam.wife = ids[0]
            else:
                fam.husb = ids[0]

        return fam

    for per_path in sorted(html_dir.glob("per*.htm")):
        file_match = re.match(r"per(\d+)\.htm", per_path.name, re.IGNORECASE)
        if not file_match:
            continue

        file_num = int(file_match.group(1))
        raw = per_path.read_text(encoding="latin-1", errors="ignore")

        anchors = list(re.finditer(r"(?is)<a name=\"(\d+)\"></a>", raw))
        for idx, anchor in enumerate(anchors):
            anchor_num = int(anchor.group(1))
            person_id = (file_num - 1) * 50 + anchor_num + 1
            start = anchor.end()
            end = anchors[idx + 1].start() if idx + 1 < len(anchors) else len(raw)
            section = raw[start:end]

            person = ensure_person(persons, person_id)

            header_match = re.search(
                r"(?is)<table[^>]*border=5[^>]*><tr><td[^>]*bgcolor=\"([^\"]+)\"[^>]*>\s*<center><font[^>]*>(.*?)</font></center>",
                section,
            )
            if header_match:
                person.sex = sex_from_color(header_match.group(1)) or person.sex
                person.name = clean_text(header_match.group(2)) or person.name

            gray_tables = list(re.finditer(r"(?is)<table[^>]*bgcolor=\"#d8d8d8\"[^>]*>(.*?)</table>", section))

            if len(gray_tables) >= 1:
                events_html = gray_tables[0].group(1)
                row_iter = re.finditer(
                    r"(?is)<tr><td[^>]*><b>(.*?)</b></td><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td></tr>",
                    events_html,
                )
                tag_map = {
                    "born": "BIRT",
                    "christened": "CHR",
                    "died": "DEAT",
                    "buried": "BURI",
                }
                for row in row_iter:
                    label = clean_text(row.group(1)).replace(":", "").strip().lower()
                    if not label:
                        continue
                    tag = tag_map.get(label)
                    if not tag:
                        continue

                    evt = person.events.get(tag, Event())
                    date_val = normalize_date(row.group(2))
                    place_val = clean_text(row.group(3))
                    src_cell = row.group(4)

                    if date_val and not evt.date:
                        evt.date = date_val
                    if place_val and place_val != "-" and not evt.place:
                        evt.place = place_val

                    link_match = re.search(r"com(\d+)\.htm", src_cell, re.IGNORECASE)
                    if link_match:
                        sid = int(link_match.group(1))
                        if sid not in evt.source_ids:
                            evt.source_ids.append(sid)
                    else:
                        source_text = clean_text(src_cell)
                        if source_text and source_text != "-":
                            sid = source_registry.get_or_create(source_text)
                            if sid and sid not in evt.source_ids:
                                evt.source_ids.append(sid)

                    person.events[tag] = evt

            if len(gray_tables) >= 2:
                attrs_html = gray_tables[1].group(1)
                attr_rows = re.finditer(r"(?is)<tr><td[^>]*><b>(.*?)</b></td><td>(.*?)</td></tr>", attrs_html)
                for row in attr_rows:
                    key = clean_text(row.group(1)).replace(":", "").strip().lower()
                    val = clean_text(row.group(2))
                    if not val or val == "-":
                        continue
                    if key == "occupation" and not person.occu:
                        person.occu = val
                    if key == "birth name" and not person.namr:
                        person.namr = val

            notes_match = re.search(r"(?is)<table[^>]*bgcolor=\"#d8d8d8\"[^>]*>\s*<tr><td><b>Notes\s*:\s*</b>(.*?)</td></tr>\s*</table>", section)
            if notes_match:
                note_val = clean_text(notes_match.group(1))
                if note_val:
                    person.note = note_val

            yellow_match = re.search(r"(?is)<table[^>]*bgcolor=\"#ffffc1\"[^>]*>(.*?)</table>", section)
            if yellow_match:
                yhtml = yellow_match.group(1)

                parent_links = re.findall(
                    r"(?is)<tr[^>]*>\s*<td[^>]*>\s*<a href=\"(per\d+\.htm#\d+)\">.*?</a>\s*</td>\s*<td[^>]*>\s*<a href=\"(per\d+\.htm#\d+)\">.*?</a>\s*</td>\s*</tr>",
                    yhtml,
                )
                if parent_links:
                    father_id = parse_person_ref(parent_links[0][0])
                    mother_id = parse_person_ref(parent_links[0][1])
                    if father_id:
                        ensure_person(persons, father_id)
                    if mother_id:
                        ensure_person(persons, mother_id)
                    if father_id or mother_id:
                        pfam = get_or_create_family(father_id, mother_id)
                        pfam.children.add(person_id)
                        if not person.famc:
                            person.famc = pfam.key

                # Only parse rows that appear under the explicit Marriage/Children header.
                marriage_block_match = re.search(
                    r"(?is)<tr[^>]*>\s*<td[^>]*><b>Marriage</b></td>\s*<td[^>]*><b>Children</b></td>\s*</tr>(.*)",
                    yhtml,
                )
                marriage_block = marriage_block_match.group(1) if marriage_block_match else ""
                marriage_rows = re.finditer(
                    r"(?is)<tr[^>]*>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>\s*</tr>",
                    marriage_block,
                )
                for row in marriage_rows:
                    left = row.group(1)
                    right = row.group(2)

                    spouse_match = re.search(r"(per\d+\.htm#\d+)", left, re.IGNORECASE)
                    spouse_id = parse_person_ref(spouse_match.group(1)) if spouse_match else None
                    if spouse_id:
                        ensure_person(persons, spouse_id)

                    left_text = clean_text(left)
                    left_text = re.sub(r"\s+-\s+.*$", "", left_text).strip()
                    marr_date = normalize_date(left_text)

                    child_ids: List[int] = []
                    child_refs = re.findall(r"(per\d+\.htm#\d+)", right, re.IGNORECASE)
                    for cref in child_refs:
                        child_id = parse_person_ref(cref)
                        if child_id:
                            ensure_person(persons, child_id)
                            child_ids.append(child_id)

                    if spouse_id is None:
                        right_text = clean_text(right)
                        # Keep single-parent/unknown-spouse families even if no children are listed.
                        single_key = (
                            f"singlemar:{person_id}:{marr_date}:"
                            f"{','.join(str(c) for c in sorted(set(child_ids)))}:{right_text}"
                        )
                        fam = families.get(single_key)
                        if fam is None:
                            fam = Family(key=single_key)
                            if person.sex == "F":
                                fam.wife = person_id
                            else:
                                fam.husb = person_id
                            families[single_key] = fam
                        if marr_date and marr_date != "-" and not fam.marr_date:
                            fam.marr_date = marr_date
                        for child_id in child_ids:
                            fam.children.add(child_id)
                        person.fams.add(fam.key)
                        continue

                    fam = get_or_create_family(person_id, spouse_id)
                    if marr_date and marr_date != "-" and not fam.marr_date:
                        fam.marr_date = marr_date

                    for child_id in child_ids:
                        fam.children.add(child_id)

                    person.fams.add(fam.key)
                    spouse = persons.get(spouse_id)
                    if spouse:
                        spouse.fams.add(fam.key)

            persons[person_id] = person

    # Re-apply spouse role guessing after all sexes are known.
    for fam in families.values():
        ids = [x for x in [fam.husb, fam.wife] if x]
        if len(ids) != 2:
            continue
        p1 = persons.get(ids[0])
        p2 = persons.get(ids[1])
        sex1 = p1.sex if p1 else ""
        sex2 = p2.sex if p2 else ""
        if sex1 == "F" and sex2 == "M":
            fam.husb, fam.wife = ids[1], ids[0]
        elif sex1 == "M" and sex2 == "F":
            fam.husb, fam.wife = ids[0], ids[1]

    return persons, families


def ged_line(level: int, tag: str, value: str = "") -> str:
    if value:
        return f"{level} {tag} {value}"
    return f"{level} {tag}"


def emit_wrapped_text(lines: List[str], first_tag: str, cont_tag: str = "CONT") -> List[str]:
    if not lines:
        return []
    out = [ged_line(1, first_tag, lines[0])]
    for line in lines[1:]:
        out.append(ged_line(2, cont_tag, line))
    return out


def build_ged(persons: Dict[int, Person], families: Dict[str, Family], source_registry: SourceRegistry) -> List[str]:
    out: List[str] = []

    today = datetime.now().strftime("%d %b %Y").upper()
    out.append("0 HEAD")
    out.append("1 SOUR WINFAM")
    out.append("2 VERS 6.01c")
    out.append(f"1 DATE {today}")
    out.append("1 DEST PAF")
    out.append("1 CHAR ANSI")
    out.append("1 FILE RECONSTRUCTED_FROM_HTML.GED")

    out.append("0 @SUB1@ SUBM")
    out.append("1 NAME Reconstructed from HTML")
    out.append("1 COMM Reverse-exported from Win-Family HTML pages")

    for sid in sorted(source_registry.sources):
        src = source_registry.sources[sid]
        out.append(f"0 @S{sid}@ SOUR")
        out.append(ged_line(1, "TITL", src.title))
        if src.text_lines:
            out.extend(emit_wrapped_text(src.text_lines, "TEXT"))

    for pid in sorted(persons):
        p = persons[pid]
        out.append(f"0 @I{pid}@ INDI")
        out.append(ged_line(1, "NAME", format_name_for_ged(p.name)))
        if p.sex:
            out.append(ged_line(1, "SEX", p.sex))

        for tag in ["BIRT", "CHR", "DEAT", "BURI"]:
            evt = p.events.get(tag)
            if not evt:
                continue
            if not evt.date and not evt.place and not evt.source_ids:
                continue
            out.append(ged_line(1, tag))
            if evt.date:
                out.append(ged_line(2, "DATE", evt.date))
            if evt.place:
                out.append(ged_line(2, "PLAC", evt.place))
            for sid in evt.source_ids:
                out.append(ged_line(2, "SOUR", f"@S{sid}@"))

        if p.occu:
            out.append(ged_line(1, "OCCU", p.occu))
        if p.namr:
            out.append(ged_line(1, "NAMR", p.namr))
        if p.note:
            out.extend(emit_wrapped_text(split_note_lines(p.note), "NOTE"))

        for fam_key in sorted(p.fams, key=lambda k: (families[k].husb or 0, families[k].wife or 0, k)):
            fam_idx = family_id_map[fam_key]
            out.append(ged_line(1, "FAMS", f"@F{fam_idx}@"))
        if p.famc:
            fam_idx = family_id_map.get(p.famc)
            if fam_idx:
                out.append(ged_line(1, "FAMC", f"@F{fam_idx}@"))

    for fam_key in sorted(families, key=lambda k: family_id_map[k]):
        fam = families[fam_key]
        fam_idx = family_id_map[fam_key]
        out.append(f"0 @F{fam_idx}@ FAM")
        if fam.husb:
            out.append(ged_line(1, "HUSB", f"@I{fam.husb}@"))
        if fam.wife:
            out.append(ged_line(1, "WIFE", f"@I{fam.wife}@"))
        if fam.marr_date:
            out.append(ged_line(1, "MARR"))
            out.append(ged_line(2, "DATE", fam.marr_date))
        for child_id in sorted(fam.children):
            out.append(ged_line(1, "CHIL", f"@I{child_id}@"))

    out.append("0 TRLR")
    return out


def assign_family_ids(families: Dict[str, Family]) -> Dict[str, int]:
    sortable: List[Tuple[int, int, int, str]] = []
    for key, fam in families.items():
        husb = fam.husb or 0
        wife = fam.wife or 0
        child_min = min(fam.children) if fam.children else 9999999
        sortable.append((min(husb, wife) if husb and wife else (husb or wife), child_min, max(husb, wife), key))

    sortable.sort()
    mapping: Dict[str, int] = {}
    for idx, (_, _, _, key) in enumerate(sortable, start=1):
        mapping[key] = idx
    return mapping


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconstruct GEDCOM from Win-Family HTML export")
    parser.add_argument("html_dir", help="Path to directory containing per*.htm/com*.htm files")
    parser.add_argument("output_ged", help="Path to output GED file")
    parser.add_argument(
        "--reference-ged",
        dest="reference_ged",
        default="",
        help="Optional GED file used to preload source IDs/titles for closer source matching",
    )
    args = parser.parse_args()

    html_dir = Path(args.html_dir)
    output_ged = Path(args.output_ged)

    if not html_dir.exists() or not html_dir.is_dir():
        raise SystemExit(f"HTML directory not found: {html_dir}")

    source_registry = SourceRegistry()
    if args.reference_ged:
        reference_ged = Path(args.reference_ged)
        if not reference_ged.exists() or not reference_ged.is_file():
            raise SystemExit(f"Reference GED not found: {reference_ged}")
        parse_reference_sources(reference_ged, source_registry)

    parse_com_sources(html_dir, source_registry)
    persons, families = parse_people_and_families(html_dir, source_registry)

    global family_id_map
    family_id_map = assign_family_ids(families)

    ged_lines = build_ged(persons, families, source_registry)
    output_ged.write_text("\n".join(ged_lines) + "\n", encoding="latin-1", errors="ignore")

    print(f"Wrote {output_ged}")
    print(f"People: {len(persons)}")
    print(f"Families: {len(families)}")
    print(f"Sources: {len(source_registry.sources)}")


if __name__ == "__main__":
    main()
