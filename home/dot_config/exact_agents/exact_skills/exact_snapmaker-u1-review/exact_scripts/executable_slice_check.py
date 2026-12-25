#!/usr/bin/env python3
"""Print the facts a Snapmaker U1 preprint review needs from one Snapmaker Orca export.

Usage: python3 -I slice_check.py EXPORT.gcode [PROJECT.3mf]

Reads files only. Prints facts, not a verdict. Standard library only.
"""
from collections import Counter, defaultdict
import hashlib
import math
import re
import sys
from typing import NamedTuple, Optional
import xml.etree.ElementTree as ET
import zipfile

STEP = 0.2          # mm between sampled points, and the size of a grid cell
SIZE = 1400         # cells per side: 280 mm
MARGIN = 25         # cells kept free below zero
REACH = 2           # cells: a line rests on anything within 0.4 mm
SUPPORT_GAP = 0.4   # mm of air allowed between support and the line it holds
MIN_RUN = 1.5       # mm of path over air worth listing
PART = -1
FILAMENT_RADIUS = 0.875      # mm, for 1.75 mm filament
PLA_DENSITY = 1.24           # g/cm3, typical for PLA, used when the export names none

PLAIN_WALLS = {"Outer wall", "Inner wall"}
# Paths inside a part normally cross open infill, so they are not checked for air.
INSIDE = {"Sparse infill", "Internal solid infill", "Internal Bridge", "Gap infill"}
KINDS = {"Support": "support", "Support interface": "interface", "Support transition": "support",
         "Brim": "brim", "Skirt": "brim", "Prime tower": "tower", "Wipe tower": "tower", "Custom": "other"}
KIND_ORDER = ("model", "support", "interface", "brim", "tower", "other")
STRAIGHT = (b"0 ", b"1 ")
ARCS = (b"2 ", b"3 ")

SETTINGS = """printer_model nozzle_diameter curr_bed_type layer_height initial_layer_print_height
initial_layer_speed initial_layer_infill_speed enable_support support_type support_style
support_threshold_angle support_on_build_plate_only support_object_xy_distance
support_top_z_distance support_bottom_z_distance support_interface_top_layers
support_interface_spacing support_filament support_interface_filament brim_type brim_width
enable_prime_tower prime_tower_width prime_tower_brim_width prime_volume
wipe_tower_no_sparse_layers purge_in_prime_tower flush_into_support flush_into_infill
filament_minimal_purge_on_wipe_tower filament_multitool_ramming_volume first_layer_print_sequence
ironing_type exclude_object textured_plate_temp textured_plate_temp_initial_layer""".split()

NEAR = sorted((dy * SIZE + dx for dy in range(-REACH, REACH + 1) for dx in range(-REACH, REACH + 1)
               if 0 < dx * dx + dy * dy <= REACH * REACH + 0.5), key=abs)


class Stroke(NamedTuple):
    """Extrusion with one object, tool and feature. Segments are (x0, y0, x1, y1)."""
    obj: Optional[str]
    tool: int
    feature: str
    width: float
    segments: list

    @property
    def kind(self):
        return KINDS.get(self.feature, "model")

    def joins(self, other):
        """Whether `other` can continue this line as one strand."""
        same = (self.obj, self.tool, self.kind) == (other.obj, other.tool, other.kind)
        return same and (self.feature in INSIDE) == (other.feature in INSIDE)


class Strand(NamedTuple):
    """Sampled points of a line printed without a break, with the stroke each came from."""
    cells: list
    strokes: list
    here: bytearray


class Loose(NamedTuple):
    """A run over air with at least one end attached to nothing."""
    obj: Optional[str]
    plain: bool
    length: float
    z: float
    start: tuple
    end: tuple


def near(grid, cell):
    if grid[cell]:
        return grid[cell]
    for step in NEAR:
        if grid[cell + step]:
            return grid[cell + step]
    return 0


def position(cell):
    return round((cell % SIZE - MARGIN) * STEP, 1), round((cell // SIZE - MARGIN) * STEP, 1)


def arc_segments(start, end, centre, counterclockwise):
    radius = math.dist(start, centre)
    begin = math.atan2(start[1] - centre[1], start[0] - centre[0])
    turn = math.atan2(end[1] - centre[1], end[0] - centre[0]) - begin
    turn = turn % (2 * math.pi) or 2 * math.pi
    if not counterclockwise:
        turn = turn - 2 * math.pi or -2 * math.pi
    count = max(2, int(abs(turn) * radius / 0.5))
    points = [(centre[0] + radius * math.cos(begin + turn * i / count),
               centre[1] + radius * math.sin(begin + turn * i / count)) for i in range(count)]
    points[0] = start
    return [(*a, *b) for a, b in zip(points, points[1:] + [end])]


class Slice:
    """Facts gathered in one pass over an export."""

    def __init__(self, path):
        self.path = path
        self.sha256 = self.slicer = "?"
        self.settings = {}
        self.heat = []                           # (line, layer, command)
        self.layers = self.changes = self.outside = 0
        self.grams = defaultdict(float)          # (tool, kind) -> mm of filament
        self.first_area = defaultdict(float)     # (object, kind) -> mm2 on the bed
        self.first_tools = defaultdict(set)      # (object, kind) -> tools
        self.contact = defaultdict(float)        # (object, part tool, support tool) -> mm of path
        self.supported = set()                   # objects with support
        self.loose = []
        self.open = defaultdict(float)           # (object, z) -> mm of path over air
        self.bridges = {}                        # object -> (length, z, middle) of the longest

        self.line = self.tool = 0
        self.x = self.y = self.z = self.last_e = 0.0
        self.height = self.width = 0.0
        self.feature, self.obj = "Custom", None
        self.relative, self.excludes = True, False
        self.strands, self.stroke = [], None
        self.broken = True
        self.printed_z = None
        self.below, self.held = bytearray(SIZE * SIZE), []

    def read(self):
        handlers = {b"G": self.move, b";": self.comment, b"T": self.select_tool,
                    b"E": self.mark_object, b"M": self.machine}
        digest = hashlib.sha256()
        with open(self.path, "rb") as file:
            for self.line, raw in enumerate(file, 1):
                digest.update(raw)
                handler = handlers.get(raw[:1])
                if handler:
                    handler(raw)
        self.end_layer()
        self.sha256 = digest.hexdigest()

    def machine(self, raw):
        code = raw[:4]
        if code in (b"M140", b"M190"):
            self.heat.append((self.line, self.layers, raw.split(b";")[0].decode("utf8", "replace").strip()))
        elif code[:3] in (b"M82", b"M83"):
            self.relative = code[:3] == b"M83"

    def select_tool(self, raw):
        match = re.match(rb"T(\d+)", raw)
        if not match or int(match[1]) == self.tool:
            return
        self.tool = int(match[1])
        self.changes += self.layers > 0
        self.stroke = None

    def mark_object(self, raw):
        if raw.startswith(b"EXCLUDE_OBJECT_START"):
            self.excludes = True
            self.obj = raw.split(b"NAME=", 1)[-1].split()[0].decode("utf8", "replace")
        elif raw.startswith(b"EXCLUDE_OBJECT_END"):
            self.obj = None
        self.stroke = None

    def comment(self, raw):
        if raw.startswith(b";TYPE:"):
            self.feature, self.stroke = raw[6:].strip().decode("utf8", "replace"), None
        elif raw.startswith(b";WIDTH:"):
            self.width, self.stroke = float(raw[7:]), None
        elif raw.startswith(b";LAYER_CHANGE"):
            self.end_layer()
            self.layers += 1
        elif raw.startswith(b";Z:"):
            self.z = float(raw[3:])
        elif raw.startswith(b";HEIGHT:"):
            self.height = float(raw[8:])
        elif raw.startswith(b"; ") and len(raw) < 4000:
            self.note(raw[2:].decode("utf8", "replace").strip())

    def note(self, text):
        if text.startswith("generated by "):
            self.slicer = text[13:]
        elif text.startswith(("printing object ", "stop printing object")):
            # Exports without EXCLUDE_OBJECT lines mark objects only this way.
            if not self.excludes:
                self.obj = None if text.startswith("stop") else text[16:].split(" id:")[0]
                self.stroke = None
        else:
            match = re.match(r"([A-Za-z][^=:]*?)\s*[=:]\s*(.*)$", text)
            if match:
                self.settings.setdefault(match[1], match[2])

    def move(self, raw):
        code = raw[1:3]
        if code not in STRAIGHT and code not in ARCS:
            if raw.startswith(b"G92") and b"E" in raw:
                self.last_e = float(raw.split(b"E", 1)[1].split()[0])
            return
        words = {word[:1]: word[1:] for word in raw.split(b";", 1)[0].split()[1:]}
        end = float(words.get(b"X", self.x)), float(words.get(b"Y", self.y))
        filament = self.filament(words)
        if end == (self.x, self.y) and code in STRAIGHT:
            return
        if filament > 0 and self.layers:
            self.extrude(words, end, code)
            self.grams[self.tool, self.stroke.kind] += filament
        else:
            self.broken, self.stroke = True, None
        self.x, self.y = end

    def filament(self, words):
        if b"E" not in words:
            return 0.0
        amount = float(words[b"E"])
        if self.relative:
            return amount
        amount, self.last_e = amount - self.last_e, amount
        return amount

    def extrude(self, words, end, code):
        if self.stroke is None:
            self.stroke = Stroke(self.obj, self.tool, self.feature, self.width, [])
            if self.broken or not self.strands[-1][-1].joins(self.stroke):
                self.strands.append([])
            self.strands[-1].append(self.stroke)
            self.broken = False
        start = self.x, self.y
        if code in ARCS:
            centre = self.x + float(words.get(b"I", 0)), self.y + float(words.get(b"J", 0))
            self.stroke.segments.extend(arc_segments(start, end, centre, code == b"3 "))
        else:
            self.stroke.segments.append((*start, *end))

    def end_layer(self):
        """Check the finished layer against what lies below it, then make it the layer below."""
        strands, self.strands, self.stroke, self.broken = self.strands, [], None, True
        if not strands:
            return
        # Printing by object starts again at the bed, where nothing below counts.
        first = self.printed_z is None or self.z < self.printed_z
        self.printed_z = self.z
        if first:
            self.held = []
        self.held = [(z, grid) for z, grid in self.held if z >= self.z - self.height - SUPPORT_GAP - 0.001]
        here, held = bytearray(SIZE * SIZE), bytearray(SIZE * SIZE)
        for strokes in strands:
            if first:
                self.add_first_layer(strokes)
            self.place(strokes, first, here, held)
        self.held.append((self.z, held))
        # A layer with only support or tower leaves the part below it in place.
        if first or any(strokes[0].kind == "model" for strokes in strands):
            self.below = here

    def add_first_layer(self, strokes):
        for stroke in strokes:
            length = sum(math.dist(s[:2], s[2:]) for s in stroke.segments)
            self.first_area[stroke.obj, stroke.kind] += stroke.width * length
            self.first_tools[stroke.obj, stroke.kind].add(stroke.tool)

    def place(self, strokes, first, here, held):
        kind = strokes[0].kind
        if kind not in ("model", "support", "interface"):
            return
        strand = self.sample(strokes, here)
        grid = here if kind == "model" else held
        if kind != "model":
            self.supported.add(strokes[0].obj)
        elif not first:
            self.trace(strand)
        for cell in strand.cells:
            grid[cell] = strokes[0].tool + 1

    def sample(self, strokes, here):
        strand, at = Strand([], [], here), 0.0
        for stroke in strokes:
            for segment in stroke.segments:
                at = self.walk(segment, at, strand.cells)
            strand.strokes.extend([stroke] * (len(strand.cells) - len(strand.strokes)))
        return strand

    def walk(self, segment, at, cells):
        """Add a point every STEP mm. Return how far into the next segment to start."""
        x0, y0, x1, y1 = segment
        length = math.hypot(x1 - x0, y1 - y0)
        while at < length:
            part = at / length
            column = int((x0 + (x1 - x0) * part) / STEP) + MARGIN
            row = int((y0 + (y1 - y0) * part) / STEP) + MARGIN
            if REACH <= column < SIZE - REACH and REACH <= row < SIZE - REACH:
                cells.append(row * SIZE + column)
            else:
                self.outside += 1
            at += STEP
        return at - length

    def holder(self, cell):
        """PART, a support tool number plus one, or 0 when nothing holds the point."""
        if near(self.below, cell):
            return PART
        for _, grid in self.held:
            tool = near(grid, cell)
            if tool:
                return tool
        return 0

    def trace(self, strand):
        start = None
        for index, (cell, stroke) in enumerate(zip(strand.cells, strand.strokes)):
            holder = self.holder(cell)
            if holder > 0:
                self.contact[stroke.obj, stroke.tool, holder - 1] += STEP
            if not holder and stroke.feature not in INSIDE:
                start = index if start is None else start
            elif start is not None:
                self.end_run(strand, start, index)
                start = None
        if start is not None:
            self.end_run(strand, start, len(strand.cells))

    def end_run(self, strand, start, end):
        cells, obj = strand.cells[start:end], strand.strokes[start].obj
        beside = sum(1 for cell in cells if near(strand.here, cell))
        self.open[obj, self.z] += (len(cells) - beside) * STEP
        length = len(cells) * STEP
        if length < MIN_RUN:
            return
        if start > 0 and end < len(strand.cells):
            if length > self.bridges.get(obj, (0,))[0]:
                self.bridges[obj] = length, self.z, position(cells[len(cells) // 2])
        elif beside * 2 < len(cells):
            features = Counter(stroke.feature for stroke in strand.strokes[start:end])
            plain = features.most_common(1)[0][0] in PLAIN_WALLS
            self.loose.append(Loose(obj, plain, length, self.z, position(cells[0]), position(cells[-1])))


def object_settings(path):
    """Settings each object or part changes, as (name, {key: value})."""
    with zipfile.ZipFile(path) as project:
        if "Metadata/model_settings.config" not in project.namelist():
            return None
        root = ET.fromstring(project.read("Metadata/model_settings.config"))
    rows = []
    for item in root.iter("object"):
        whole = read_metadata(item)
        rows.append((whole.get("name", "?"), whole))
        for part in item.findall("part"):
            data = read_metadata(part)
            own = {key: value for key, value in data.items() if whole.get(key) != value}
            rows.append((data.get("name", "?"), own))
    return rows


def read_metadata(node):
    return {item.get("key"): item.get("value") for item in node.findall("metadata") if item.get("key")}


def fold(name):
    """Drop the copy number, so copies of one object share a row."""
    return re.sub(r"_copy_\d+$", "", name) if name else name


def short(name):
    if not name:
        return "outside objects"
    name = re.sub(r"_id_(\d+)$", r" #\1", fold(name))
    return name if len(name) <= 44 else name[:20] + "..." + name[-21:]


class Report:
    """Print the report sections from the gathered facts."""

    def __init__(self, facts):
        self.facts = facts
        self.copies = defaultdict(set)
        for obj, _ in facts.first_area:
            self.copies[fold(obj)].add(obj)
        self.supported = {fold(obj) for obj in facts.supported}

    def label(self, obj):
        count = len(self.copies.get(fold(obj), ()))
        return short(obj) + (f" x{count}" if count > 1 else "")

    def flagged(self, obj):
        return self.label(obj) + ("" if fold(obj) in self.supported else " [no support]")

    @staticmethod
    def rows(lines, limit=None):
        lines = list(lines)
        for line in lines[:limit]:
            print(f"  {line}")
        if not lines:
            print("  none found")
        elif limit and len(lines) > limit:
            print(f"  and {len(lines) - limit} more")

    def listed(self, key):
        """One value per tool from a settings line."""
        return [part.strip() for part in re.split("[,;]", self.facts.settings.get(key, ""))]

    def header(self):
        facts = self.facts
        print(f"SHA-256 {facts.sha256}")
        print(f"Slicer {facts.slicer}; {facts.layers} layers; "
              f"{facts.settings.get('estimated printing time (normal mode)', '?')}")
        print("\nPLATE-WIDE SETTINGS (objects can override these)")
        self.rows(f"{key} = {facts.settings[key]}" for key in SETTINGS if key in facts.settings)
        missing = [key for key in SETTINGS if key not in facts.settings]
        if missing:
            print("  not in file: " + ", ".join(missing))

    def overrides(self, objects):
        print("\nOBJECT OVERRIDES")
        if objects is None:
            print("  unverified: no project 3MF given, or it has no object settings")
            return
        plate, changed = self.facts.settings, defaultdict(lambda: defaultdict(list))
        for name, data in objects:
            for key in data.keys() & plate.keys():
                if data[key] != plate[key]:
                    changed[key][data[key]].append(short(name))
        lines = []
        for key, values in sorted(changed.items()):
            line = f"{key}: plate-wide {plate[key]}"
            for value, names in values.items():
                holders = ", ".join(names) if len(names) < 4 else f"{len(names)} objects or parts"
                line += f"; {value} on {holders}"
            lines.append(line)
        self.rows(lines)

    def heat(self):
        print("\nBED HEAT COMMANDS (line, layer, command)")
        self.rows(("%d, %d, %s" % row for row in self.facts.heat), 12)

    def filament(self):
        print("\nFILAMENT BY TOOL (grams on printed paths)")
        facts, totals = self.facts, self.listed("filament used [g]")
        colours, types = self.listed("filament_colour"), self.listed("filament_type")
        densities = self.listed("filament_density")
        lines = []
        counted = {tool for tool, total in enumerate(totals) if total and float(total)}
        for tool in sorted(counted | {tool for tool, _ in facts.grams}):
            def value(values, default="?"):
                return values[tool] if tool < len(values) and values[tool] else default
            grams_per_mm = math.pi * FILAMENT_RADIUS ** 2 / 1000 * float(value(densities, PLA_DENSITY))
            grams = {kind: facts.grams[tool, kind] * grams_per_mm for kind in KIND_ORDER if (tool, kind) in facts.grams}
            lines.append(f"T{tool} {value(colours)} {value(types)}: "
                         + (", ".join(f"{kind} {amount:.2f}" for kind, amount in grams.items()) or "no paths")
                         + f"; paths {sum(grams.values()):.2f}, slicer {value(totals)}")
        self.rows(lines)
        print(f"  tool changes {facts.changes}; slicer says {facts.settings.get('total filament change', '?')}")

    def contact(self):
        print("\nSUPPORT CONTACT (mm of model path resting on support, copies added together)")
        touch, pairs = Counter(), Counter()
        for (obj, part, support), length in self.facts.contact.items():
            touch[fold(obj)] += length
            if part != support:
                pairs[fold(obj), part, support] += length
        self.rows((f"{self.label(obj)}: {length:.0f}" for obj, length in touch.most_common()), 12)
        print("SUPPORT COLOR DIFFERS FROM THE PART IT TOUCHES (mm)")
        self.rows((f"{self.label(obj)}: T{part} part on T{support} support, {length:.0f}"
                   for (obj, part, support), length in pairs.most_common() if length >= 1), 12)

    def first_layer(self):
        print("\nFIRST LAYER (mm2 on the bed, smallest model contact first)")
        area = self.facts.first_area

        def size(obj):
            return area.get((obj, "model"), 0)

        smallest = sorted((min(group, key=size) for obj, group in self.copies.items() if obj), key=size)
        if None in self.copies:
            print(f"  outside objects: {self.first_parts(None)}")
        self.rows((f"{self.label(obj)}: {self.first_parts(obj)}" for obj in smallest), 10)
        print("PART BRIMS")
        self.rows((self.label(obj) for obj in smallest if (obj, "brim") in area), 12)

    def first_parts(self, obj):
        area, tools = self.facts.first_area, self.facts.first_tools
        return ", ".join(f"{kind} {area[obj, kind]:.0f} ({'/'.join(f'T{t}' for t in sorted(tools[obj, kind]))})"
                         for kind in KIND_ORDER if (obj, kind) in area)

    def loose_ends(self, title, plain):
        print(f"\n{title}")
        groups = defaultdict(list)
        for run in self.facts.loose:
            if run.plain == plain:
                groups[fold(run.obj)].append(run)
        lines = []
        for obj, runs in sorted(groups.items(), key=lambda item: -len(item[1])):
            low, high = min(run.z for run in runs), max(run.z for run in runs)
            # Copies repeat each spot, so show the runs of one copy.
            one = max(runs, key=lambda run: run.length).obj
            worst = sorted((run for run in runs if run.obj == one), key=lambda run: -run.length)[:3]
            lines.append(f"{self.flagged(obj)}: {len(runs)} at z {low:g}{f'-{high:g}' if high > low else ''}; longest "
                         + "; ".join(f"{run.length:.1f} mm at z {run.z:g} {run.start} to {run.end}" for run in worst))
        self.rows(lines)

    def over_air(self):
        self.loose_ends(f"WALLS OVER AIR WITH A LOOSE END ({MIN_RUN} mm or longer, not marked as overhang)", True)
        self.loose_ends(f"OVERHANGS AND UNDERSIDES WITH A LOOSE END ({MIN_RUN} mm or longer)", False)
        print("\nMOST PATH OVER AIR IN ONE LAYER (walls, bridges and undersides)")
        worst = {}
        for (obj, z), length in self.facts.open.items():
            worst[fold(obj)] = max(worst.get(fold(obj), (0, 0, obj)), (length, z, obj))
        lines = []
        for length, z, obj in sorted(worst.values(), key=lambda row: -row[0]):
            span, height, middle = self.facts.bridges.get(obj, (0, 0, None))
            lines.append(f"{self.flagged(obj)}: {length:.0f} mm at z {z:g}"
                         + (f"; longest bridge {span:.1f} mm at z {height:g} {middle}" if middle else ""))
        self.rows(lines, 15)
        if self.facts.outside:
            print(f"  unverified: {self.facts.outside} path points fell outside the checked area")


def main(arguments):
    if len(arguments) not in (1, 2) or arguments[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if arguments[:1] in (["-h"], ["--help"]) else 2
    facts = Slice(arguments[0])
    try:
        facts.read()
        objects = object_settings(arguments[1]) if len(arguments) == 2 else None
    except (OSError, zipfile.BadZipFile, ET.ParseError) as error:
        print(f"Cannot read the input: {error}")
        return 2
    except (ValueError, IndexError) as error:
        print(f"Cannot read the export, damaged at line {facts.line}: {error}")
        return 2
    if not facts.layers:
        print("No ;LAYER_CHANGE markers: not an Orca export. Nothing was checked.")
        return 2
    report = Report(facts)
    report.header()
    report.overrides(objects)
    report.heat()
    report.filament()
    report.contact()
    report.first_layer()
    report.over_air()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
