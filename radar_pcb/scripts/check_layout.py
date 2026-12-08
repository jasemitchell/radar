"""Phase 4 layout checks on the routed board. Reads the board only: it never saves.

Run with KiCad's bundled Python from the project folder:

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/check_layout.py [radar_pcb.kicad_pcb]

Reports, in mm:
  1. B.Cu tracks: every B.Cu run (connected B.Cu track of one net), its length, the
     segments over 5 mm (FAIL), and the F.Cu signal tracks that cross over it (NOTE: their
     return current detours round the slot; section 2 says whether the plane is split).
  2. The GND planes: places where the B.Cu plane narrows below 2 mm (pieces joined to the
     rest only through such necks, and which parts sit above them), and every F.Cu pour
     region with the number of vias tying it to the plane.
  3. Routed path lengths for decoupling, feedback and input parts (centre to centre along
     the copper).
  4. I against Q: track length, B.Cu length and via count for each mirrored net pair.
  5. SMD GND pads without a GND via within 1 mm (via edge to pad edge).
  6. Tracks narrower than their net class.
  7. Pin-1 dots next to U1 pin 1 and U2 pin 1.
Zones are refilled in memory first, so the plane checks see the current tracks.
Exit status 1 if any FAIL.
"""
import heapq
import math
import os
import sys
from collections import defaultdict

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase2_place import MIRROR  # noqa: E402  I part -> mirrored Q part

BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"
OX, OY = 109.0, 72.0
MM = pcbnew.FromMM

B_CU_SEGMENT_LIMIT = 5.0
NECK = 2.0                    # plane narrower than this counts as a neck
NECK_MIN_AREA = 2.0           # ignore pieces smaller than this (mm2): just pour corners
LENGTH_MATCH = 1.0
DETOUR = 1.5                  # routed length allowed above the straight line, feedback/input            # I/Q length difference to flag
FANOUT_LIMIT = 1.0
TOL = 1000                    # 1 um, in nm

# (what, part, other footprint, its pin, limit). The part's pad on the pin's net is used.
# Decoupling and supply caps: limit on the routed length itself.
ROUTED = [
    ("U1 decoupling C8 to VDD", "C8", "U1", "4", 3.0),
    ("DAC decoupling C18 to VDD", "C18", "U3", "1", 3.0),
    ("LDO input cap C11 to VIN", "C11", "U2", "3", 3.0),
    ("LDO output cap C12 to VOUT", "C12", "U2", "5", 3.0),
    ("K-LC5 100n C16 to J2 VCC", "C16", "J2", "4", 5.0),
    ("K-LC5 10u C15 to J2 VCC", "C15", "J2", "4", 8.0),
] + [
    # Feedback and input parts: placement already set their distance (Phase 2 checks), so
    # the limit here is on the detour, the routed length minus the straight line.
    ("%s feedback %s to pin %s" % (ch, ref, pin), ref, "U1", pin, -DETOUR)
    for ch, parts, pins in (("I st1", ("R3", "C2"), ("1", "2")), ("I st2", ("R5", "C4"), ("7", "6")),
                            ("Q st1", ("R8", "C6"), ("14", "13")), ("Q st2", ("R10", "C9"), ("8", "9")))
    for ref in parts for pin in pins
] + [
    ("I st2 input R4 to -IN", "R4", "U1", "6", -DETOUR),
    ("Q st2 input R9 to -IN", "R9", "U1", "9", -DETOUR),
    # Accepted in Phase 2: the input has to go down the inside of U1's row (pin 1's output
    # leaves on the outside), round pin 1: about 2 mm more than the straight line.
    ("I st1 input R2 to -IN", "R2", "U1", "2", -2.5),
    ("Q st1 input R7 to -IN", "R7", "U1", "13", -2.5),
]
PIN1 = [("U1", "1"), ("U2", "1"), ("U3", "1")]
PIN1_RADIUS = 3.0

results = {"FAIL": 0, "NOTE": 0}


def mark(ok, note=False):
    if ok:
        return "ok"
    key = "NOTE" if note else "FAIL"
    results[key] += 1
    return key


def bxy(v):
    return pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY


def mm(nm):
    return pcbnew.ToMM(int(nm))


def key(v):
    return (int(v.x), int(v.y))


def seg_point_dist(p, a, b):
    ax, ay, bx, by, px, py = a[0], a[1], b[0], b[1], p[0], p[1]
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def segments_cross(a, b, c, d):
    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 0) - (v < 0)
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return o1 * o2 < 0 and o3 * o4 < 0


def poly_area(ps, i):
    """Area of polygon i of a SHAPE_POLY_SET, holes subtracted (nm2)."""
    a = ps.Outline(i).Area()
    for j in range(ps.HoleCount(i)):
        a -= ps.Hole(i, j).Area()
    return a


# --- copper graph, for routed path lengths ---------------------------------------------

class NetGraph:
    def __init__(self, board):
        self.adj = defaultdict(list)
        tracks = defaultdict(list)
        vias = defaultdict(list)
        for t in board.GetTracks():
            (vias if t.GetClass() == "PCB_VIA" else tracks)[t.GetNetname()].append(t)
        pads = defaultdict(list)
        for f in board.GetFootprints():
            for p in f.Pads():
                pads[p.GetNetname()].append(p)
        for net, segs in tracks.items():
            for s in segs:
                a, b = key(s.GetStart()), key(s.GetEnd())
                self.link(a, b, math.dist(a, b))
            for s in segs:
                for end in (s.GetStart(), s.GetEnd()):
                    e = key(end)
                    for p in pads[net]:
                        if p.HitTest(end, 0):
                            self.link(e, ("pad", p.GetParentFootprint().GetReference(), p.GetNumber()),
                                      math.dist(e, key(p.GetPosition())))
                    for v in vias[net]:
                        if v.HitTest(end, 0):
                            self.link(e, ("via", key(v.GetPosition())), math.dist(e, key(v.GetPosition())))
                    for o in segs:          # T-junction onto the middle of another segment
                        a, b = key(o.GetStart()), key(o.GetEnd())
                        if e not in (a, b) and seg_point_dist(e, a, b) < TOL:
                            self.link(e, a, math.dist(e, a))
                            self.link(e, b, math.dist(e, b))

        for net, segs in tracks.items():          # a track running straight through a pad
            for s in segs:
                a, b = key(s.GetStart()), key(s.GetEnd())
                for p in pads[net]:
                    c = key(p.GetPosition())
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    L2 = dx * dx + dy * dy
                    t = 0 if L2 == 0 else max(0, min(1, ((c[0] - a[0]) * dx + (c[1] - a[1]) * dy) / L2))
                    q = (a[0] + t * dx, a[1] + t * dy)
                    if 0 < t < 1 and p.HitTest(pcbnew.VECTOR2I(int(q[0]), int(q[1])), 0):
                        node = ("pad", p.GetParentFootprint().GetReference(), p.GetNumber())
                        self.link(a, node, math.dist(a, q) + math.dist(q, c))
                        self.link(b, node, math.dist(b, q) + math.dist(q, c))

    def link(self, a, b, w):
        self.adj[a].append((b, w))
        self.adj[b].append((a, w))

    def path(self, src, dst):
        best = {src: 0.0}
        q = [(0.0, 0, src)]
        n = 0
        while q:
            d, _, u = heapq.heappop(q)
            if u == dst:
                return mm(d)
            if d > best.get(u, float("inf")):
                continue
            for v, w in self.adj[u]:
                nd = d + w
                if nd < best.get(v, float("inf")):
                    best[v] = nd
                    n += 1
                    heapq.heappush(q, (nd, n, v))
        return None


# --- checks ------------------------------------------------------------------------------

def check_b_cu(board):
    print("\n1. B.Cu tracks (each one cuts a slot in the GND plane)")
    segs = [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetLayer() == pcbnew.B_Cu]
    f_sig = [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetLayer() == pcbnew.F_Cu
             and t.GetNetname() != "GND"]
    # group B.Cu segments into runs: same net, touching ends (or a T)
    parent = list(range(len(segs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, s in enumerate(segs):
        for j in range(i):
            o = segs[j]
            if s.GetNetname() != o.GetNetname():
                continue
            ends_s = (key(s.GetStart()), key(s.GetEnd()))
            ends_o = (key(o.GetStart()), key(o.GetEnd()))
            if any(seg_point_dist(e, *ends_o) < TOL for e in ends_s) or any(seg_point_dist(e, *ends_s) < TOL for e in ends_o):
                parent[find(i)] = find(j)
    runs = defaultdict(list)
    for i, s in enumerate(segs):
        runs[find(i)].append(s)
    if not runs:
        print("  none")
    total = 0.0
    for n, run in enumerate(sorted(runs.values(), key=lambda r: -sum(t.GetLength() for t in r)), 1):
        length = mm(sum(t.GetLength() for t in run))
        total += length
        xs = [bxy(p) for t in run for p in (t.GetStart(), t.GetEnd())]
        crossings = set()
        for t in run:
            a, b = key(t.GetStart()), key(t.GetEnd())
            for f in f_sig:
                if f.GetNetname() != t.GetNetname() and segments_cross(a, b, key(f.GetStart()), key(f.GetEnd())):
                    crossings.add(f.GetNetname())
        longest = max(mm(t.GetLength()) for t in run)
        print("  run %d: %-14s %5.1f mm in %d segment(s), x %.1f-%.1f y %.1f-%.1f"
              % (n, run[0].GetNetname(), length, len(run), min(x for x, _ in xs), max(x for x, _ in xs),
                 min(y for _, y in xs), max(y for _, y in xs)))
        print("         longest segment %.1f mm (limit %.0f) %s" % (longest, B_CU_SEGMENT_LIMIT,
                                                                  mark(longest <= B_CU_SEGMENT_LIMIT)))
        # Informational: a short hop exists to cross a signal. Whether the plane is actually
        # split is measured in section 2.
        print("         F.Cu signals crossing over it: %s %s"
              % (", ".join(sorted(crossings)) or "none", mark(not crossings, note=True)))
    print("  total B.Cu track: %.1f mm" % total)


def check_planes(board, fps):
    print("\n2. GND planes")
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    tht_gnd = [p for f in fps.values() for p in f.Pads()
               if p.GetNetname() == "GND" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    for z in board.Zones():
        layer = z.GetLayer()
        fill = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(layer))
        fill.Unfracture()
        print("  %s: %d region(s), %.0f mm2" % (z.GetZoneName(), fill.OutlineCount(),
                                                sum(poly_area(fill, i) for i in range(fill.OutlineCount())) / 1e12))
        if layer == pcbnew.B_Cu:
            eroded = pcbnew.SHAPE_POLY_SET(fill)
            eroded.Deflate(MM(NECK / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
            pieces = []
            for i in range(eroded.OutlineCount()):
                piece = pcbnew.SHAPE_POLY_SET()
                piece.AddOutline(eroded.Outline(i))
                for j in range(eroded.HoleCount(i)):
                    piece.AddHole(eroded.Hole(i, j))
                piece.Inflate(MM(NECK / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
                pieces.append((poly_area(piece, 0) / 1e12, piece))
            pieces.sort(key=lambda p: -p[0])
            small = [(a, p) for a, p in pieces[1:] if a >= NECK_MIN_AREA]
            print("    necks under %.0f mm wide split the plane into %d piece(s) of %.0f mm2 or more"
                  % (NECK, 1 + len(small), NECK_MIN_AREA))
            print("      main piece %.0f mm2" % pieces[0][0])
            for a, p in small:
                bb = p.BBox()
                over = sorted({r for r, f in fps.items() if p.Contains(f.GetPosition())},
                              key=lambda r: (r[0], int(r[1:]) if r[1:].isdigit() else 0))
                n_via = sum(1 for v in vias if p.Contains(v.GetPosition())) + sum(1 for t in tht_gnd if p.Contains(t.GetPosition()))
                l, t_ = bxy(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop()))
                r, b = bxy(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
                # A piece matters when circuitry above it returns current through the neck
                print("      piece %.0f mm2 at x %.1f-%.1f y %.1f-%.1f, GND vias/pins in it: %d, parts above: %s %s"
                      % (a, l, r, t_, b, n_via, ", ".join(over) or "none",
                         mark(False, note=not over) + (" (nothing above it)" if not over else "")))
        else:
            for i in range(fill.OutlineCount()):
                region = pcbnew.SHAPE_POLY_SET()
                region.AddOutline(fill.Outline(i))
                for j in range(fill.HoleCount(i)):
                    region.AddHole(fill.Hole(i, j))
                n = sum(1 for v in vias if region.Contains(v.GetPosition()))
                bb = region.BBox()
                l, t_ = bxy(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop()))
                r, b = bxy(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
                print("    region %d: %4.0f mm2 at x %.1f-%.1f y %.1f-%.1f, %d via(s) to the plane %s"
                      % (i + 1, poly_area(region, 0) / 1e12, l, r, t_, b, n,
                         "ok" if n >= 2 else mark(False, note=True) + " (stitch it in this phase)"))


def check_paths(board, fps, graph):
    print("\n3. Routed path lengths, pad centre to pin centre along the copper (straight line in brackets)")
    for what, ref, other, pin, limit in ROUTED:
        target = fps[other].FindPadByNumber(pin)
        net = target.GetNetname()
        pads = [p for p in fps[ref].Pads() if p.GetNetname() == net]
        if not pads:
            print("  %-30s %s has no pad on %s %s" % (what, ref, net, mark(False)))
            continue
        d = graph.path(("pad", ref, pads[0].GetNumber()), ("pad", other, pin))
        if d is None:
            print("  %-30s no track path %s" % (what, mark(False)))
            continue
        line = mm(math.dist(key(pads[0].GetPosition()), key(target.GetPosition())))
        if limit < 0:
            print("  %-30s %5.1f mm (%4.1f)  detour %4.1f (limit %.1f) %s"
                  % (what, d, line, d - line, -limit, mark(d - line <= -limit)))
        else:
            print("  %-30s %5.1f mm (%4.1f)  limit %.0f %s" % (what, d, line, limit, mark(d <= limit)))


def check_iq(board, fps):
    print("\n4. I against Q (mirrored nets)")
    pairs = {}
    for i_ref, q_ref in MIRROR.items():
        for p in fps[i_ref].Pads():
            i_net = p.GetNetname()
            q_net = fps[q_ref].FindPadByNumber(p.GetNumber()).GetNetname()
            if i_net != q_net:
                pairs[i_net] = q_net
    stats = defaultdict(lambda: [0.0, 0.0, 0])
    for t in board.GetTracks():
        s = stats[t.GetNetname()]
        if t.GetClass() == "PCB_VIA":
            s[2] += 1
        else:
            s[0] += mm(t.GetLength())
            if t.GetLayer() == pcbnew.B_Cu:
                s[1] += mm(t.GetLength())
    print("  %-16s %-16s %7s %7s %6s  %s" % ("I net", "Q net", "I mm", "Q mm", "diff", "B.Cu mm / vias (I, Q)"))
    for i_net, q_net in sorted(pairs.items()):
        a, b = stats[i_net], stats[q_net]
        diff = abs(a[0] - b[0])
        print("  %-16s %-16s %7.1f %7.1f %6.1f  %.1f/%d, %.1f/%d  %s"
              % (i_net, q_net, a[0], b[0], diff, a[1], a[2], b[1], b[2], mark(diff <= LENGTH_MATCH)))


def check_fanout(board, fps):
    print("\n5. SMD GND pads: nearest GND via (via edge to pad edge, limit %.0f mm)" % FANOUT_LIMIT)
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    for ref in sorted(fps, key=lambda r: (r[0], int(r[1:]) if r[1:].isdigit() else 0)):
        for p in fps[ref].Pads():
            if p.GetNetname() != "GND" or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            bb = p.GetBoundingBox()
            best = None
            for v in vias:
                c = v.GetPosition()
                dx = max(bb.GetLeft() - c.x, 0, c.x - bb.GetRight())
                dy = max(bb.GetTop() - c.y, 0, c.y - bb.GetBottom())
                g = max(0.0, mm(math.hypot(dx, dy)) - mm(v.GetWidth(pcbnew.F_Cu)) / 2)
                best = g if best is None else min(best, g)
            print("  %-4s pad %s  %s %s" % (ref, p.GetNumber(), "none" if best is None else "%.2f" % best,
                                           mark(best is not None and best <= FANOUT_LIMIT)))


def check_widths(board):
    print("\n6. Tracks narrower than their net class")
    ns = board.GetDesignSettings().m_NetSettings
    narrow = defaultdict(list)
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            continue
        # KiCad 10 names a net's effective class "Power,Default": the first one wins
        want = ns.GetNetClassByName(t.GetNetClassName().split(",")[0]).GetTrackWidth()
        if t.GetWidth() < want - TOL:
            narrow[(t.GetNetname(), t.GetNetClassName().split(",")[0], mm(t.GetWidth()), mm(want))].append(t)
    if not narrow:
        print("  none")
    for (net, cls, w, want), ts in sorted(narrow.items()):
        where = ", ".join("(%.1f, %.1f)" % bxy(t.GetStart()) for t in ts[:4]) + (" ..." if len(ts) > 4 else "")
        # U2's GND pin sits 0.35 mm from pins 1 and 3: 0.4 mm is the widest that fits (Phase 3)
        known = net == "GND" and w >= 0.4 and all(abs(bxy(t.GetStart())[0] - 38.5) < 1.5 and abs(bxy(t.GetStart())[1] - 41.1) < 1 for t in ts)
        print("  %-16s %-7s %d segment(s) at %.2f, class wants %.2f: %s %s"
              % (net, cls, len(ts), w, want, where,
                 "accepted (U2 pin 2 fan-out, between pins 1 and 3)" if known else mark(False)))


def check_pin1(board, fps):
    print("\n7. Pin-1 dots (F.Cu)")
    dots = [d.GetCenter() for d in board.GetDrawings()
            if d.GetClass() == "PCB_SHAPE" and d.GetLayer() == pcbnew.F_Cu and d.GetShape() == pcbnew.SHAPE_T_CIRCLE]
    for ref, pin in PIN1:
        pad = fps[ref].FindPadByNumber(pin).GetPosition()
        d = min((mm(math.dist(key(c), key(pad))) for c in dots), default=None)
        print("  %s pin %s: %s %s" % (ref, pin, "dot %.1f mm away" % d if d is not None else "no dot",
                                      mark(d is not None and d <= PIN1_RADIUS)))


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())      # in memory only
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    print("Layout checks:", BOARD_FILE)
    check_b_cu(board)
    check_planes(board, fps)
    check_paths(board, fps, NetGraph(board))
    check_iq(board, fps)
    check_fanout(board, fps)
    check_widths(board)
    check_pin1(board, fps)
    print("\nRESULT: %d FAIL, %d NOTE" % (results["FAIL"], results["NOTE"]))
    sys.stdout.flush()
    os._exit(1 if results["FAIL"] else 0)


if __name__ == "__main__":
    main()
