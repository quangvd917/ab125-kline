#!/usr/bin/env python3
"""Generate the KiCad schematic of the K-Line board with the C3 on it (see design.py).

Every pin gets a short wire stub and a net label, so the circuit is defined by the
NETS table below rather than by drawn wires. Re-run after editing, then open
kline_l9637d.kicad_pro in KiCad (or run kicad-cli sch erc).
"""

import re
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
KICAD_SYMBOLS = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols")
PROJECT = "kline_l9637d_c3"
SHEET_UUID = "6c1c4d2e-5f0b-4a7e-9b35-1f8e0d3a7c12"


def symbol_uuid(ref):
    """Stable id shared with gen_pcb.py so KiCad links each footprint to its symbol."""
    return str(uuid.uuid5(uuid.UUID(SHEET_UUID), ref))

# ---------------------------------------------------------------- s-expressions


class Str(str):
    """Quoted string atom."""


def parse(text):
    tokens = re.findall(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+', text)
    stack = [[]]
    for t in tokens:
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        elif t.startswith('"'):
            stack[-1].append(Str(t[1:-1]))  # keep escapes as-is
        else:
            stack[-1].append(t)
    return stack[0][0]


def dump(node, indent=0):
    if isinstance(node, Str):
        return '"' + node + '"'
    if not isinstance(node, list):
        return str(node)
    pad = "\t" * indent
    simple = all(not isinstance(c, list) for c in node)
    if simple or len(dump_flat(node)) < 90:
        return dump_flat(node)
    inner = "\n".join(pad + "\t" + dump(c, indent + 1) for c in node[1:])
    return f"({dump(node[0])}\n{inner}\n{pad})"


def dump_flat(node):
    if isinstance(node, Str):
        return '"' + node + '"'
    if not isinstance(node, list):
        return str(node)
    return "(" + " ".join(dump_flat(c) for c in node) + ")"


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def S(text):
    return parse(text)


def uid():
    return Str(str(uuid.uuid4()))


# ---------------------------------------------------------------- symbols

_lib_cache = {}


def load_lib(lib):
    if lib not in _lib_cache:
        path = HERE / f"{lib}.kicad_sym"
        if not path.exists():
            path = KICAD_SYMBOLS / f"{lib}.kicad_sym"
        _lib_cache[lib] = parse(path.read_text())
    return _lib_cache[lib]


def get_symbol(lib_id):
    """Return a flattened copy of the library symbol, named lib_id for embedding."""
    lib, name = lib_id.split(":")
    syms = {s[1]: s for s in find(load_lib(lib), "symbol")}
    sym = syms[name]
    ext = find(sym, "extends")
    if ext:
        parent = parse(dump_flat(syms[ext[0][1]]))
        props = find(sym, "property")
        body = [c for c in parent[2:] if not (isinstance(c, list) and c[0] == "property")]
        for c in body:
            if isinstance(c, list) and c[0] == "symbol":
                c[1] = Str(c[1].replace(ext[0][1], name, 1))
        flat = ["symbol", Str(name)] + [c for c in body if not (isinstance(c, list) and c[0] == "symbol")]
        flat += props + [c for c in body if isinstance(c, list) and c[0] == "symbol"]
        sym = flat
    else:
        sym = parse(dump_flat(sym))
    sym[1] = Str(lib_id)
    return sym


def symbol_pins(sym):
    """[(number, x, y, angle)] for body style 1 (and common pins)."""
    pins = []
    for sub in find(sym, "symbol"):
        m = re.search(r"_(\d+)_(\d+)$", sub[1])
        if m and m.group(2) not in ("0", "1"):
            continue
        for p in find(sub, "pin"):
            at = find(p, "at")[0]
            num = find(p, "number")[0][1]
            pins.append((str(num), float(at[1]), float(at[2]), int(float(at[3])) if len(at) > 3 else 0))
    return pins


# ---------------------------------------------------------------- design

from design import PARTS, NOTES

STUB = 2.54


def label_justify(angle):
    return "left bottom" if angle in (0, 90) else "right bottom"


def build():
    lib_symbols = ["lib_symbols"]
    used = {}
    items = []

    for ref, lib_id, value, fp, (x, y), nets in PARTS:
        if lib_id not in used:
            used[lib_id] = get_symbol(lib_id)
            lib_symbols.append(used[lib_id])
        sym = used[lib_id]
        pins = symbol_pins(sym)
        is_power = lib_id.startswith("power:")
        vertical = all(a in (90, 270) for _, _, _, a in pins) and pins

        rx, ry = (x + 3.81, y - 1.27) if vertical else (x, y - 5.08)
        vx, vy = (x + 3.81, y + 1.27) if vertical else (x, y + 5.08)
        justify = "(justify left)" if vertical else ""
        if ref.startswith("U1"):
            rx, ry, vx, vy = x - 8.89, y - 12.7, x, y + 15.24
        if ref.startswith("J"):
            rx, ry, vx, vy = x, y - 10.16, x, y + 10.16
        if ref.startswith("Q"):
            rx, ry, vx, vy = x + 6.35, y - 1.27, x + 6.35, y + 1.27
            justify = "(justify left)"
        if ref.startswith("H"):
            rx, ry, vx, vy = x, y - 5.08, x, y + 5.08
        hide = "(hide yes)" if is_power else ""

        inst = S(f'''(symbol (lib_id "{lib_id}") (at {x} {y} 0) (unit 1)
            (exclude_from_sim no) (in_bom {"no" if is_power or ref.startswith("H") else "yes"}) (on_board {"no" if is_power else "yes"}) (dnp no)
            (uuid "{symbol_uuid(ref)}")
            (property "Reference" "{ref}" (at {rx} {ry} 0) (effects (font (size 1.27 1.27)) {justify} {hide}))
            (property "Value" "{value}" (at {vx} {vy} 0) (effects (font (size 1.27 1.27)) {justify}))
            (property "Footprint" "{fp}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))
            (property "Datasheet" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))
            (property "Description" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes))))''')
        for num, *_ in pins:
            inst.append(["pin", Str(num), ["uuid", uid()]])
        inst.append(S(f'(instances (project "{PROJECT}" (path "/{SHEET_UUID}" (reference "{ref}") (unit 1))))'))
        items.append(inst)

        for num, px, py, angle in pins:
            if num not in nets:
                if nets:  # parts with a net map must list every pin
                    raise SystemExit(f"{ref} pin {num} has no net")
                continue
            ex, ey = round(x + px, 2), round(y - py, 2)  # library Y axis points up
            net = nets[num]
            if net is None:
                items.append(S(f'(no_connect (at {ex} {ey}) (uuid "{uuid.uuid4()}"))'))
                continue
            out = (angle + 180) % 360  # direction away from the body
            dx, dy = {0: (STUB, 0), 90: (0, -STUB), 180: (-STUB, 0), 270: (0, STUB)}[out]
            lx, ly = round(ex + dx, 2), round(ey + dy, 2)
            items.append(S(f'(wire (pts (xy {ex} {ey}) (xy {lx} {ly})) (stroke (width 0) (type default)) (uuid "{uuid.uuid4()}"))'))
            items.append(S(f'(label "{net}" (at {lx} {ly} {out}) (fields_autoplaced yes) '
                           f'(effects (font (size 1.27 1.27)) (justify {label_justify(out)})) (uuid "{uuid.uuid4()}"))'))

    for (x, y), text in NOTES:
        text = text.replace("\n", "\\n")
        items.append(S(f'(text "{text}" (exclude_from_sim no) (at {x} {y} 0) '
                       f'(effects (font (size 1.524 1.524) (thickness 0.3) bold) (justify left bottom)) (uuid "{uuid.uuid4()}"))'))

    sch = S(f'''(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0")
        (uuid "{SHEET_UUID}") (paper "A4")
        (title_block (title "K-Line reader with ESP32-C3 SuperMini (L9637D) - Air Blade 125") (date "2026-11-03") (rev "2")))''')
    sch.append(lib_symbols)
    sch.extend(items)
    sch.append(S('(sheet_instances (path "/" (page "1")))'))
    sch.append(S("(embedded_fonts no)"))
    (HERE / f"{PROJECT}.kicad_sch").write_text(dump(sch) + "\n")
    print(f"Wrote {PROJECT}.kicad_sch with {len(PARTS)} parts")


if __name__ == "__main__":
    build()
