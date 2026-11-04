#!/usr/bin/env python3
"""Generate the single-sided PCB of the K-Line board with the ESP32-C3 SuperMini on it.

Run with KiCad's own Python, from the project folder:
  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 tools/gen_pcb.py

Copper is on B.Cu only: SMD parts sit on the copper side, through-hole parts are inserted from
the top. Coordinates below are top views in mm from the top-left corner of the board.
Re-running overwrites kline_l9637d_c3.kicad_pcb, including any manual edits.
"""

import heapq
import json
import math
import random
import sys
import time
import uuid
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from design import PARTS  # noqa: E402

PROJECT_DIR = HERE.parent
PCB_PATH = PROJECT_DIR / "kline_l9637d_c3.kicad_pcb"
KICAD_FP = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
SHEET_UUID = "6c1c4d2e-5f0b-4a7e-9b35-1f8e0d3a7c12"

W, H = 70.0, 38.0            # board size
ORIGIN = (100.0, 100.0)      # where the board sits on the KiCad sheet

CLEARANCE = 0.45             # routing clearance, a little above the 0.4 mm DRC rule
EDGE_MARGIN = 0.8
WIDTH = {"default": 0.6, "+12V_IN": 0.9, "VBAT": 0.9, "VS": 0.9, "+5V_BUCK": 0.9, "+5V": 0.9, "GND": 0.9}
GRID = 0.2

# ref: (x, y, rotation, side)
PLACEMENT = {
    "U2": (11.0, 10.9, 0, "F"),
    "U3": (36.5, 10.0, 180, "F"),
    "C3": (36.5, 10.0, 0, "B"),
    "D5": (23.2, 5.0, 270, "B"),
    "U1": (31.0, 29.0, 0, "B"),
    "C5": (27.0, 22.5, 0, "B"),
    "C4": (36.5, 23.0, 0, "B"),
    "C2": (50.5, 15.5, 0, "B"),
    "C1": (53.5, 11.5, 0, "F"),
    "L1": (52.0, 5.0, 180, "B"),
    "D1": (58.5, 11.0, 270, "B"),
    "D3": (61.5, 5.0, 0, "B"),
    "D2": (41.0, 22.0, 270, "B"),
    "R1": (44.0, 26.0, 0, "B"),
    "D4": (56.0, 24.0, 270, "B"),
    "J1": (63.0, 20.0, 90, "F"),
    "H1": (4.0, H - 4.0, 0, "F"),
    "H2": (W - 4.0, H - 4.0, 0, "F"),
    "H3": (45.0, H - 4.0, 0, "F"),
}
NC_PIN_NAMES = {
    "U1": {"2": "LO"},
    "U2": {"6": "GPIO2", "7": "GPIO1", "8": "GPIO0", "9": "GPIO5", "10": "GPIO6", "11": "GPIO7",
           "12": "GPIO8", "13": "GPIO9", "14": "GPIO10", "15": "GPIO20", "16": "GPIO21"},
}
# Keep copper away from the C3's ceramic antenna (end of the C3 opposite the USB port).
ANTENNA_KEEPOUT = (6.0, 21.2, 16.0, 24.5)


def mm(v):
    return pcbnew.FromMM(v)


def to_board(x, y):
    return pcbnew.VECTOR2I(mm(x + ORIGIN[0]), mm(y + ORIGIN[1]))


def net_name(n):
    return "/" + n


def load_footprint(fp_id):
    lib, name = fp_id.split(":")
    path = PROJECT_DIR / "kline.pretty" if lib == "kline" else KICAD_FP / (lib + ".pretty")
    fp = pcbnew.FootprintLoad(str(path), name)
    if fp is None:
        raise SystemExit("Footprint not found: " + fp_id)
    fp.SetFPIDAsString(fp_id) if hasattr(fp, "SetFPIDAsString") else None
    return fp


def enlarge_pads(ref, fp):
    """Bigger through-hole pads, easier to drill and solder on a home-made board."""
    sizes = {"J1": (2.1, 2.5, 0.95), "C1": (2.1, 2.1, 0.9)}
    if ref in sizes:
        sx, sy, drill = sizes[ref]
        for p in fp.Pads():
            p.SetSize(pcbnew.VECTOR2I(mm(sx), mm(sy)))
            p.SetDrillSize(pcbnew.VECTOR2I(mm(drill), mm(drill)))


def build_board():
    board = pcbnew.BOARD()
    nets = {}

    def get_net(name):
        if name not in nets:
            n = pcbnew.NETINFO_ITEM(board, name)
            board.Add(n)
            nets[name] = n
        return nets[name]

    for ref, lib_id, value, fp_id, _, pin_nets in PARTS:
        if not fp_id:
            continue
        fp = load_footprint(fp_id)
        fp.SetReference(ref)
        fp.SetValue(value)
        symbol_id = uuid.uuid5(uuid.UUID(SHEET_UUID), ref)
        fp.SetPath(pcbnew.KIID_PATH("/" + str(symbol_id)))
        enlarge_pads(ref, fp)
        board.Add(fp)
        x, y, rot, side = PLACEMENT[ref]
        pos = to_board(x, y)
        fp.SetPosition(pos)
        if side == "B":
            fp.Flip(pos, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            num = pad.GetNumber()
            if not num:
                continue
            net = pin_nets.get(num)
            if net is None and num in pin_nets:
                pad.SetNet(get_net("unconnected-(%s-%s-Pad%s)" % (ref, NC_PIN_NAMES[ref][num], num)))
            elif net:
                pad.SetNet(get_net(net_name(net)))

    outline = pcbnew.PCB_SHAPE(board)
    outline.SetShape(pcbnew.SHAPE_T_RECT)
    outline.SetStart(to_board(0, 0))
    outline.SetEnd(to_board(W, H))
    outline.SetLayer(pcbnew.Edge_Cuts)
    outline.SetWidth(mm(0.1))
    board.Add(outline)
    return board, nets


class Router:
    """Small 8-direction A* router on a grid, one copper layer."""

    def __init__(self, board):
        self.nx = int(W / GRID) + 1
        self.ny = int(H / GRID) + 1
        self.pads = []   # (netname, x0, y0, x1, y1)
        self.holes = []
        for fp in board.GetFootprints():
            for p in fp.Pads():
                bb = p.GetBoundingBox()
                x0 = pcbnew.ToMM(bb.GetLeft()) - ORIGIN[0]
                x1 = pcbnew.ToMM(bb.GetRight()) - ORIGIN[0]
                y0 = pcbnew.ToMM(bb.GetTop()) - ORIGIN[1]
                y1 = pcbnew.ToMM(bb.GetBottom()) - ORIGIN[1]
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    self.holes.append((x0, y0, x1, y1))
                elif p.IsOnLayer(pcbnew.B_Cu):
                    self.pads.append((p.GetNetname(), x0, y0, x1, y1))
        self.segments = []  # (netname, x0, y0, x1, y1, width)

    def reset(self):
        self.segments = []

    def blocked_map(self, net, width):
        blocked = bytearray(self.nx * self.ny)
        hw = width / 2
        m = int((EDGE_MARGIN + hw) / GRID) + 1
        for iy in range(self.ny):
            for ix in range(self.nx):
                if ix < m or iy < m or ix >= self.nx - m or iy >= self.ny - m:
                    blocked[iy * self.nx + ix] = 1

        def block_rect(x0, y0, x1, y1, r):
            for iy in range(max(0, int((y0 - r) / GRID)), min(self.ny, int((y1 + r) / GRID) + 2)):
                for ix in range(max(0, int((x0 - r) / GRID)), min(self.nx, int((x1 + r) / GRID) + 2)):
                    px, py = ix * GRID, iy * GRID
                    dx = max(x0 - px, 0, px - x1)
                    dy = max(y0 - py, 0, py - y1)
                    if dx * dx + dy * dy < r * r:
                        blocked[iy * self.nx + ix] = 1

        for n, x0, y0, x1, y1 in self.pads:
            if n != net:
                block_rect(x0, y0, x1, y1, CLEARANCE + hw)
        for x0, y0, x1, y1 in self.holes:
            block_rect(x0, y0, x1, y1, 0.6 + hw)
        block_rect(*ANTENNA_KEEPOUT, hw + 0.2)
        for n, x0, y0, x1, y1, w in self.segments:
            if n == net:
                continue
            r = CLEARANCE + hw + w / 2
            for iy in range(max(0, int((min(y0, y1) - r) / GRID)), min(self.ny, int((max(y0, y1) + r) / GRID) + 2)):
                for ix in range(max(0, int((min(x0, x1) - r) / GRID)), min(self.nx, int((max(x0, x1) + r) / GRID) + 2)):
                    px, py = ix * GRID, iy * GRID
                    vx, vy = x1 - x0, y1 - y0
                    l2 = vx * vx + vy * vy
                    t = max(0, min(1, ((px - x0) * vx + (py - y0) * vy) / l2)) if l2 > 0 else 0
                    ex, ey = px - x0 - t * vx, py - y0 - t * vy
                    if ex * ex + ey * ey < r * r:
                        blocked[iy * self.nx + ix] = 1
        return blocked

    def pad_cells(self, pad, blocked):
        """Free grid cells on the pad, closest to its centre first."""
        n, x0, y0, x1, y1 = pad
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        cells = []
        for iy in range(int(y0 / GRID), int(y1 / GRID) + 2):
            for ix in range(int(x0 / GRID), int(x1 / GRID) + 2):
                px, py = ix * GRID, iy * GRID
                if x0 <= px <= x1 and y0 <= py <= y1 and 0 <= ix < self.nx and 0 <= iy < self.ny:
                    if not blocked[iy * self.nx + ix]:
                        cells.append((abs(px - cx) + abs(py - cy), ix, iy))
        return [(ix, iy) for _, ix, iy in sorted(cells)]

    def astar(self, starts, goals, blocked):
        nx = self.nx
        goal = set(gy * nx + gx for gx, gy in goals)
        gxs = [g[0] for g in goals]
        gys = [g[1] for g in goals]
        gcx, gcy = sum(gxs) / len(gxs), sum(gys) / len(gys)

        def h(i):
            dx, dy = abs(i % nx - gcx), abs(i // nx - gcy)
            return max(dx, dy) + 0.414 * min(dx, dy)

        dist = {}
        prev = {}
        heap = []
        for sx, sy in starts:
            i = sy * nx + sx
            dist[(i, 0)] = 0
            heapq.heappush(heap, (h(i), 0.0, i, 0))
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
        while heap:
            _, g, i, d = heapq.heappop(heap)
            if g > dist.get((i, d), 1e18):
                continue
            if i in goal:
                path = [i]
                key = (i, d)
                while key in prev:
                    key = prev[key]
                    path.append(key[0])
                return path[::-1]
            x, y = i % nx, i // nx
            for nd, (dx, dy) in enumerate(dirs, 1):
                xx, yy = x + dx, y + dy
                if not (0 <= xx < nx and 0 <= yy < self.ny):
                    continue
                j = yy * nx + xx
                if blocked[j]:
                    continue
                step = 1.414 if dx and dy else 1.0
                ng = g + step + (0.0 if d == nd or d == 0 else 1.5)  # discourage needless bends
                if ng < dist.get((j, nd), 1e18):
                    dist[(j, nd)] = ng
                    prev[(j, nd)] = (i, d)
                    heapq.heappush(heap, (ng + h(j), ng, j, nd))
        return None

    def route_net(self, net, partial=False):
        """Connect all pads of a net. With partial=True, pads that cannot be reached are
        skipped (the ground pour may still join them) and listed in self.skipped."""
        self.skipped = []
        width = WIDTH.get(net[1:], WIDTH["default"])
        pads = [p for p in self.pads if p[0] == net]
        if len(pads) < 2:
            return True
        blocked = self.blocked_map(net, width)
        # Connect the pad set as a tree, nearest pad first.
        todo = list(pads)
        # Start in the middle of the board: edge pads can be boxed in by other nets.
        todo.sort(key=lambda p: math.hypot((p[1] + p[3]) / 2 - W / 2, (p[2] + p[4]) / 2 - H / 2))
        first = todo.pop(0)
        tree = list(self.pad_cells(first, blocked))
        connected = [first]
        while todo:
            def gap(p):
                cx, cy = (p[1] + p[3]) / 2, (p[2] + p[4]) / 2
                return min(math.hypot(cx - (c[1] + c[3]) / 2, cy - (c[2] + c[4]) / 2) for c in connected)
            todo.sort(key=gap)
            target = todo.pop(0)
            goals = self.pad_cells(target, blocked)
            path = self.astar(tree, goals, blocked) if goals and tree else None
            if path is None:
                if not partial:
                    return False
                self.skipped.append(target)
                continue
            pts = [(i % self.nx, i // self.nx) for i in path]
            # Merge collinear steps into straight segments.
            corners = [pts[0]]
            for a, b, c in zip(pts, pts[1:], pts[2:]):
                if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
                    corners.append(b)
            corners.append(pts[-1])
            for a, b in zip(corners, corners[1:]):
                self.segments.append((net, a[0] * GRID, a[1] * GRID, b[0] * GRID, b[1] * GRID, width))
            # The end cells lie on the pads, so the copper joins without extra stubs.
            tree.extend(pts)
            tree.extend(self.pad_cells(target, blocked))
            connected.append(target)
        return True


def route_all(board):
    router = Router(board)
    all_nets = sorted(set(p[0] for p in router.pads if p[0] and not p[0].startswith("unconnected")))
    # The tight signals first, power next; ground goes last and may stay partial.
    base = ["/RX", "/TX", "/+3V3", "/KLINE", "/VS", "/KPU", "/+5V", "/+5V_BUCK", "/+12V_IN", "/VBAT"]
    base = [n for n in base if n in all_nets] + [n for n in all_nets if n not in base and n != "/GND"]
    best = None
    random.seed(1)
    start = time.time()
    attempt = 0
    while time.time() - start < 120 and attempt < 200:
        attempt += 1
        order = list(base)
        if attempt > 1:
            random.shuffle(order)
        router.reset()
        failed = [n for n in order if not router.route_net(n)]
        router.route_net("/GND", partial=True)
        skipped = len(router.skipped)
        length = sum(math.hypot(s[3] - s[1], s[4] - s[2]) for s in router.segments)
        score = (len(failed), skipped, length)
        if best is None or score < best[0]:
            best = (score, failed, list(router.segments), order, [(p[1], p[2]) for p in router.skipped])
            print("attempt %d: failed=%s gnd_skipped=%d length=%.0f mm" % (attempt, failed, skipped, length), flush=True)
        if not failed and not skipped and attempt >= 8:
            break
    return best


def add_tracks(board, nets, segments):
    for net, x0, y0, x1, y1, w in segments:
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(to_board(x0, y0))
        t.SetEnd(to_board(x1, y1))
        t.SetWidth(mm(w))
        t.SetLayer(pcbnew.B_Cu)
        t.SetNet(nets[net])
        board.Add(t)


def join_module_pad_pairs(board, nets):
    """Join the two holes of each MP1584 terminal directly with copper."""
    fp = board.FindFootprintByReference("U3")
    by_num = {}
    for p in fp.Pads():
        by_num.setdefault(p.GetNumber(), []).append(p)
    for pads in by_num.values():
        a, b = pads[0], pads[1]
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(a.GetPosition())
        t.SetEnd(b.GetPosition())
        t.SetWidth(mm(0.9))
        t.SetLayer(pcbnew.B_Cu)
        t.SetNet(a.GetNet())
        board.Add(t)


def add_copper_labels(board):
    """Etched labels on the copper side, mirrored so they read correctly from below."""
    labels = [("+12V", 67.3, 15.0), ("K", 67.3, 17.5), ("GND", 67.3, 20.0), ("AB125 K-LINE C3", 22.0, 34.5)]
    for text, x, y in labels:
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetPosition(to_board(x, y))
        t.SetLayer(pcbnew.B_Cu)
        t.SetMirrored(True)
        t.SetTextSize(pcbnew.VECTOR2I(mm(1.1), mm(1.1)))
        t.SetTextThickness(mm(0.25))
        board.Add(t)


def rect_zone(board, x0, y0, x1, y1):
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.B_Cu)
    o = z.Outline()
    o.NewOutline()
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        v = to_board(x, y)
        o.Append(v.x, v.y)
    board.Add(z)
    return z


def add_zones(board, nets):
    keep = rect_zone(board, *ANTENNA_KEEPOUT)
    keep.SetIsRuleArea(True)
    keep.SetDoNotAllowZoneFills(True)
    keep.SetDoNotAllowTracks(True)
    keep.SetDoNotAllowVias(True)
    keep.SetDoNotAllowPads(False)
    keep.SetDoNotAllowFootprints(False)

    gnd = rect_zone(board, 0, 0, W, H)
    gnd.SetNet(nets["/GND"])
    gnd.SetLocalClearance(mm(0.5))
    gnd.SetMinThickness(mm(0.5))
    gnd.SetThermalReliefGap(mm(0.5))
    gnd.SetThermalReliefSpokeWidth(mm(0.8))
    gnd.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    # Filled afterwards by: kicad-cli pcb drc --refill-zones --save-board (ZONE_FILLER crashes here).


def main():
    board, nets = build_board()
    if "--place-only" in sys.argv:
        pcbnew.SaveBoard(str(PCB_PATH), board)
        return
    cache = HERE / "routing_cache.json"
    if "--reuse" in sys.argv:
        segments = [tuple(x) for x in json.loads(cache.read_text())]
    else:
        score, failed, segments, order, skipped = route_all(board)
        print("final: failed=%s gnd_skipped=%d length=%.0f mm" % (failed, len(skipped), score[2]), flush=True)
        cache.write_text(json.dumps(segments))
    add_tracks(board, nets, segments)
    join_module_pad_pairs(board, nets)
    add_copper_labels(board)
    pcbnew.SaveBoard(str(PCB_PATH), board)  # keep the routing even if the fill below fails
    add_zones(board, nets)
    pcbnew.SaveBoard(str(PCB_PATH), board)
    print("saved", flush=True)


if __name__ == "__main__":
    main()
