#!/usr/bin/env python3
"""Print the facts a Snapmaker U1 preprint review needs from one Orca export.

Usage: python3 -I slice_check.py EXPORT.gcode [PROJECT.3mf]

Reads files only. Prints facts, not a verdict. Standard library only.
"""
import hashlib
import math
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

GRID = 5            # cells per mm
SIZE = 1400         # cells per side: 280 mm
OFFSET = 25         # cells of margin below zero
REACH = 2           # a line counts as resting on anything within 0.4 mm
SUPPORT_LAYERS = 3  # support can sit this many layers down, across the top gap
MIN_RUN = 1.5       # mm of path over air worth listing
# Paths inside a part normally cross open infill, so they are not checked for air.
INSIDE = {"Sparse infill", "Internal solid infill", "Internal Bridge", "Gap infill"}

SETTINGS = """printer_model nozzle_diameter curr_bed_type layer_height initial_layer_print_height
initial_layer_speed initial_layer_infill_speed enable_support support_type support_style
support_threshold_angle support_on_build_plate_only support_object_xy_distance
support_top_z_distance support_bottom_z_distance support_interface_top_layers
support_interface_spacing support_filament support_interface_filament brim_type brim_width
enable_prime_tower prime_tower_width prime_tower_brim_width prime_volume
wipe_tower_no_sparse_layers purge_in_prime_tower flush_into_support flush_into_infill
filament_minimal_purge_on_wipe_tower filament_multitool_ramming_volume first_layer_print_sequence
ironing_type exclude_object textured_plate_temp textured_plate_temp_initial_layer""".split()

NEAR = sorted(((dy * SIZE + dx) for dy in range(-REACH, REACH + 1) for dx in range(-REACH, REACH + 1)
               if 0 < dx * dx + dy * dy <= REACH * REACH + 0.5),
              key=lambda o: abs(o))


def kind_of(feature):
    if feature.startswith("Support"):
        return "interface" if "interface" in feature else "support"
    if feature in ("Brim", "Skirt"):
        return "brim"
    if feature in ("Prime tower", "Wipe tower"):
        return "tower"
    if feature == "Custom":
        return "startup"
    return "model"


def fold(name):
    """Drop the copy number, so copies of one object share a row."""
    return re.sub(r"_copy_\d+$", "", name) if name else name


def short(name):
    if not name:
        return "outside objects"
    name = re.sub(r"_id_(\d+)$", r" #\1", fold(name))
    return name if len(name) <= 44 else name[:20] + "..." + name[-21:]


class Slice:
    def __init__(self, path):
        self.path = path
        self.settings, self.header = {}, {}
        self.grams = defaultdict(float)       # (tool, kind) -> mm of filament
        self.net = defaultdict(float)         # tool -> net mm of filament
        self.first = defaultdict(float)       # (object, kind) -> mm2 on the bed
        self.contact = defaultdict(float)     # (object, model tool, support tool) -> mm of path
        self.first_tools = defaultdict(set)   # (object, kind) -> tools on layer one
        self.support_tools = defaultdict(set)
        self.model_tools = defaultdict(set)
        self.air = []
        self.bridges = Counter()
        self.longest = {}
        self.open = defaultdict(float)       # (object, z) -> mm of path over air
        self.heat = []
        self.changes = self.layers = 0
        self.outside = 0

    def read(self):
        digest = hashlib.sha256()
        x = y = 0.0
        width, feature, kind = 0.42, "", "startup"
        obj, tool, z, relative = None, 0, 0.0, True
        last_e = 0.0
        paths, current, key = [], None, None
        self.below = bytearray(SIZE * SIZE)
        self.supports = []
        started = named = False
        with open(self.path, "rb") as fh:
            for number, raw in enumerate(fh, 1):
                digest.update(raw)
                c = raw[:1]
                if c == b"G":
                    code = raw[1:3]
                    if code in (b"1 ", b"0 ", b"2 ", b"3 "):
                        nx, ny, e, i, j = x, y, None, 0.0, 0.0
                        for word in raw.split(b";", 1)[0].split()[1:]:
                            letter = word[:1]
                            if letter == b"X":
                                nx = float(word[1:])
                            elif letter == b"Y":
                                ny = float(word[1:])
                            elif letter == b"E":
                                e = float(word[1:])
                            elif letter == b"I":
                                i = float(word[1:])
                            elif letter == b"J":
                                j = float(word[1:])
                        if e is None:
                            e = 0.0
                        elif not relative:
                            e, last_e = e - last_e, e
                        if e:
                            self.net[tool] += e
                        if nx == x and ny == y and code in (b"1 ", b"0 "):
                            continue
                        if e > 0 and started:
                            self.grams[tool, kind] += e
                            if kind != "startup":
                                now = (kind, obj, tool, feature)
                                if current is None or key != now:
                                    current, key = [], now
                                    paths.append((now, width, current))
                                if code in (b"2 ", b"3 "):
                                    self.arc(current, x, y, nx, ny, i, j, code == b"3 ")
                                else:
                                    current.append((x, y, nx, ny))
                        else:
                            current = None
                        x, y = nx, ny
                    elif raw.startswith(b"G92") and b"E" in raw:
                        last_e = float(raw.split(b"E", 1)[1].split()[0])
                elif c == b";":
                    if raw.startswith(b";TYPE:"):
                        feature = raw[6:].strip().decode("utf8", "replace")
                        kind = kind_of(feature)
                    elif raw.startswith(b";WIDTH:"):
                        width = float(raw[7:])
                    elif raw.startswith(b";LAYER_CHANGE"):
                        if started:
                            self.finish(z, paths)
                        started, paths, current = True, [], None
                        self.layers += 1
                    elif raw.startswith(b";Z:"):
                        z = float(raw[3:])
                    elif raw.startswith(b"; printing object ") and not named:
                        obj, current = raw[18:].decode("utf8", "replace").split(" id:")[0].strip(), None
                    elif raw.startswith(b"; stop printing object") and not named:
                        obj, current = None, None
                    elif raw.startswith(b"; ") and (b"=" in raw or b":" in raw) and len(raw) < 4000:
                        text = raw[2:].decode("utf8", "replace").strip()
                        m = re.match(r"([A-Za-z][^=:]*?)\s*[=:]\s*(.*)$", text)
                        if m:
                            self.settings.setdefault(m[1], m[2])
                    elif raw.startswith(b"; generated by"):
                        self.header["slicer"] = raw[15:].decode("utf8", "replace").strip()
                elif c == b"T" and raw[1:2].isdigit():
                    new = int(re.match(rb"T(\d+)", raw)[1])
                    if started and new != tool:
                        self.changes += 1
                    if new != tool:
                        current = None
                    tool = new
                elif c == b"E" and raw.startswith(b"EXCLUDE_OBJECT_START"):
                    named = True
                    obj, current = raw.split(b"NAME=", 1)[1].split()[0].decode("utf8", "replace"), None
                elif c == b"E" and raw.startswith(b"EXCLUDE_OBJECT_END"):
                    obj, current = None, None
                elif c == b"M":
                    if raw.startswith((b"M140", b"M190")):
                        self.heat.append((number, self.layers, raw.split(b";")[0].decode().strip()))
                    elif raw.startswith(b"M83"):
                        relative = True
                    elif raw.startswith(b"M82"):
                        relative = False
        if started:
            self.finish(z, paths)
        self.header["sha256"] = digest.hexdigest()

    @staticmethod
    def arc(out, x, y, nx, ny, i, j, ccw):
        cx, cy = x + i, y + j
        r = math.hypot(i, j)
        a, b = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
        sweep = (b - a) % (2 * math.pi) if ccw else -((a - b) % (2 * math.pi))
        if not sweep:
            sweep = 2 * math.pi if ccw else -2 * math.pi
        n = max(2, int(abs(sweep) * r / 0.5))
        px, py = x, y
        for k in range(1, n + 1):
            qx, qy = cx + r * math.cos(a + sweep * k / n), cy + r * math.sin(a + sweep * k / n)
            out.append((px, py, qx, qy))
            px, py = qx, qy

    def finish(self, z, paths):
        below, supports = self.below, self.supports
        here = bytearray(SIZE * SIZE)
        held = bytearray(SIZE * SIZE)
        first = self.layers == 1
        limit = SIZE * SIZE - REACH * SIZE - REACH
        low = REACH * SIZE + REACH
        for (kind, obj, tool, feature), width, segments in paths:
            if kind == "model":
                self.model_tools[obj].add(tool)
            elif kind in ("support", "interface"):
                self.support_tools[obj, kind].add(tool)
            if first:
                self.first[obj, kind] += width * sum(math.hypot(c - a, d - b) for a, b, c, d in segments)
                self.first_tools[obj, kind].add(tool)
            if kind in ("tower", "brim"):
                continue
            samples = []
            carry = 0.0
            for a, b, c, d in segments:
                length = math.hypot(c - a, d - b)
                if not length:
                    continue
                at = carry
                while at < length:
                    f = at / length
                    cell = (int((b + (d - b) * f) * GRID) + OFFSET) * SIZE + int((a + (c - a) * f) * GRID) + OFFSET
                    if low <= cell < limit:
                        samples.append(cell)
                    else:
                        self.outside += 1
                    at += 0.2
                carry = at - length
            if kind == "model" and not first:
                self.check(z, obj, tool, feature, samples, below, supports, here)
            target = here if kind == "model" else held
            for cell in samples:
                target[cell] = tool + 1
        self.below = here
        self.supports = [held] + supports[:SUPPORT_LAYERS - 1]

    def check(self, z, obj, tool, feature, samples, below, supports, here):
        run, side = [], 0
        count = len(samples)
        for index in range(count + 1):
            free = False
            if index < count:
                cell = samples[index]
                if not below[cell]:
                    for o in NEAR:
                        if below[cell + o]:
                            break
                    else:
                        under = 0
                        for layer in supports:
                            under = layer[cell]
                            if not under:
                                for o in NEAR:
                                    under = layer[cell + o]
                                    if under:
                                        break
                            if under:
                                break
                        if under:
                            self.contact[obj, tool, under - 1] += 0.2
                        else:
                            free = feature not in INSIDE
            if free:
                run.append(index)
                if here[cell] or any(here[cell + o] for o in NEAR):
                    side += 1
                else:
                    self.open[obj, z] += 0.2
            elif run:
                length = len(run) * 0.2
                if length >= MIN_RUN:
                    anchors = (run[0] > 0) + (run[-1] < count - 1)
                    if anchors == 2 or side >= 0.5 * len(run):
                        if anchors == 2 and length > self.longest.get(obj, (0,))[0]:
                            m = samples[run[len(run) // 2]]
                            self.longest[obj] = (length, z, *self.where(m))
                        self.bridges[obj] += 1
                    else:
                        self.air.append((obj, z, feature, length, anchors, *self.where(samples[run[0]]),
                                         *self.where(samples[run[-1]])))
                run, side = [], 0

    @staticmethod
    def where(cell):
        return round((cell % SIZE - OFFSET) / GRID, 1), round((cell // SIZE - OFFSET) / GRID, 1)


def overrides(path):
    rows = []
    with zipfile.ZipFile(path) as z:
        if "Metadata/model_settings.config" not in z.namelist():
            return None
        root = ET.fromstring(z.read("Metadata/model_settings.config"))
    skip = {"name", "matrix", "source_file", "source_object_id", "source_volume_id", "source_offset_x",
            "source_offset_y", "source_offset_z", "source_in_inches", "source_in_meters", "module"}
    for item in root.iter("object"):
        whole = {}
        for node in [item, *item.findall("part")]:
            data = {m.get("key"): m.get("value") for m in node.findall("metadata") if m.get("key")}
            kept = {k: v for k, v in data.items() if k not in skip and whole.get(k) != v}
            if node is item:
                whole = kept
            if kept:
                rows.append((("  part " if node is not item else "") + data.get("name", "?"), kept))
    return rows


def main(argv):
    if len(argv) not in (2, 3) or argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv[1:2] in (["-h"], ["--help"]) else 2
    s = Slice(argv[1])
    try:
        s.read()
        rows = overrides(argv[2]) if len(argv) == 3 else None
    except (OSError, zipfile.BadZipFile, ET.ParseError) as error:
        print(f"Cannot read the input: {error}")
        return 2
    if not s.layers:
        print("No ;LAYER_CHANGE markers: not an Orca export. Nothing was checked.")
        return 2
    get = s.settings.get
    density = [float(v) for v in (get("filament_density") or "1.24").split(",")]
    colours = (get("filament_colour") or "").split(";")
    types = (get("filament_type") or "").split(";")
    said = [float(v) for v in (get("filament used [g]") or "").split(",") if v.strip()]

    def pick(values, n, default):
        return values[n] if n < len(values) else default

    def grams(mm, tool):
        return mm * math.pi * 0.875 ** 2 * pick(density, tool, 1.24) / 1000

    print(f"SHA-256 {s.header['sha256']}")
    print(f"Slicer {s.header.get('slicer', '?')}; {s.layers} layers; {get('estimated printing time (normal mode)', '?')}")
    print("\nPLATE-WIDE SETTINGS (objects can override these)")
    print("  " + "\n  ".join(f"{k} = {s.settings[k]}" for k in SETTINGS if k in s.settings))
    missing = [k for k in SETTINGS if k not in s.settings]
    if missing:
        print("  not in file: " + ", ".join(missing))

    print("\nOBJECT OVERRIDES")
    if rows is None:
        print("  unverified: no project 3MF given, or it has no object settings")
    changed = defaultdict(lambda: defaultdict(list))
    for name, data in rows or []:
        for key, value in data.items():
            if key in s.settings and value != s.settings[key]:
                changed[key][value].append(name)
    for key, values in sorted(changed.items()):
        print(f"  {key}: plate-wide {s.settings[key]}; " + "; ".join(
            f"{value} on " + (", ".join(map(short, names)) if len(names) < 4 else f"{len(names)} objects or parts")
            for value, names in sorted(values.items(), key=lambda i: -len(i[1]))))
    if rows and not changed:
        print("  none differ from the plate")

    print("\nBED HEAT COMMANDS (line, layer, command)")
    for row in s.heat[:12]:
        print("  %d, %d, %s" % row)

    print("\nFILAMENT BY TOOL (grams on printed paths)")
    tools = sorted({t for t, _ in s.grams} | {n for n, v in enumerate(said) if v})
    for t in tools:
        parts = ", ".join(f"{k} {grams(s.grams[t, k], t):.2f}" for k in ("model", "support", "interface", "brim", "tower")
                          if s.grams.get((t, k)))
        print(f"  T{t} {pick(colours, t, '?')} {pick(types, t, '?')}: {parts}; slicer total {pick(said, t, '?')}")
    print(f"  tool changes {s.changes}; slicer says {get('total filament change', '?')}")

    print("\nSUPPORT CONTACT (mm of model path resting on support, copies added together)")
    copies = defaultdict(set)
    for obj, _ in s.first:
        copies[fold(obj)].add(obj)
    times = lambda o: f" x{len(copies[o])}" if len(copies[o]) > 1 else ""
    touch, pairs = Counter(), Counter()
    for (obj, model, support), mm in s.contact.items():
        touch[fold(obj)] += mm
        pairs[fold(obj), model, support] += mm
    wrong = [(mm, *key) for key, mm in pairs.items() if key[1] != key[2] and mm >= 1]
    print("  " + ("; ".join(f"{short(o)}{times(o)} {mm:.0f}" for o, mm in touch.most_common(12)) or "none"))
    if len(touch) > 12:
        print(f"  and {len(touch) - 12} more objects")
    print("  support color differs from the part it touches: " + ("" if wrong else "none"))
    for mm, obj, model, support in sorted(wrong, key=lambda i: -i[0])[:12]:
        print(f"    {short(obj)}: T{model} part on T{support} support, {mm:.0f}")
    if len(wrong) > 12:
        print(f"    and {len(wrong) - 12} more")

    print("\nFIRST LAYER (mm2 on the bed, smallest model contact first)")
    used = lambda o: ", ".join(f"{k} {s.first[o, k]:.0f} ({'/'.join(f'T{t}' for t in sorted(s.first_tools[o, k]))})"
                               for k in ("model", "support", "interface", "brim", "tower") if (o, k) in s.first)
    contact = lambda o: s.first.get((o, "model"), 0)
    names = sorted((min(group, key=contact) for o, group in copies.items() if o), key=contact)
    for obj in [None] * any(o is None for o, _ in s.first) + names[:10]:
        print(f"  {short(obj)}{times(fold(obj))}: {used(obj)}")
    if len(names) > 10:
        print(f"  and {len(names) - 10} more objects")
    brims = [short(o) for o in names if (o, "brim") in s.first]
    print(f"  part brims: {', '.join(brims[:12]) or 'none marked inside an object'}" +
          (f" and {len(brims) - 12} more" if len(brims) > 12 else ""))

    propped = {fold(o) for o, _ in s.support_tools}
    label = lambda o: short(o) + times(o) + ("" if o in propped else " [no support]")
    groups = defaultdict(list)
    for row in s.air:
        groups[fold(row[0]), "wall" if row[2] in ("Outer wall", "Inner wall") else "overhang"].append(row)

    def loose(title, name, limit):
        found = sorted(((o, r) for (o, k), r in groups.items() if k == name),
                       key=lambda i: (-len(i[1]), -max(r[3] for r in i[1])))
        print(f"\n{title}")
        if not found:
            print("  none found")
        for obj, rows in found[:limit]:
            _, z, _, length, _, x0, y0, x1, y1 = max(rows, key=lambda r: r[3])
            low, high = min(r[1] for r in rows), max(r[1] for r in rows)
            print(f"  {label(obj)}: {len(rows)} at z {low:g}{f'-{high:g}' if high > low else ''}; longest {length:.1f} mm at z {z:g}, "
                  f"({x0}, {y0}) to ({x1}, {y1})")
        if len(found) > limit:
            print(f"  and {len(found) - limit} more objects")

    loose(f"WALLS STARTING OR ENDING IN MIDAIR ({MIN_RUN} mm or longer, no line beside them)", "wall", 12)
    loose("OVERHANGS AND UNDERSIDES WITH A LOOSE END", "overhang", 8)

    print("\nMOST PATH OVER AIR IN ONE LAYER (walls, bridges and undersides)")
    worst = {}
    for (obj, z), mm in s.open.items():
        if mm > worst.get(fold(obj), (0,))[0]:
            worst[fold(obj)] = (mm, z, obj)
    for obj, (mm, z, one) in sorted(worst.items(), key=lambda i: -i[1][0])[:15]:
        span = s.longest.get(one)
        print(f"  {label(obj)}: {mm:.0f} mm at z {z:g}" + (
            f"; longest bridge {span[0]:.1f} mm at z {span[1]:g} ({span[2]}, {span[3]})" if span else ""))
    if s.outside:
        print(f"  unverified: {s.outside} path points fell outside the checked area")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
