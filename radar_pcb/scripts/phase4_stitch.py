"""Phase 4: GND stitching vias joining the F.Cu pour to the B.Cu plane.

Run with KiCad's bundled Python (KiCad must not have the board open):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/phase4_stitch.py [radar_pcb.kicad_pcb] [--remove-only]

--remove-only takes the stitching vias out and places none (before re-routing, so old vias
don't sit where new tracks will go; run again without it once routing is done).

Two passes, both placing GND vias (0.5 mm hole, 1.3 mm pad: the lab technician's size) only where the via sits
wholly inside the poured copper on BOTH layers (so it really ties them together and never
crowds another net), off every pad, off every part's courtyard and off silkscreen:

  Sites are found with island removal off, so a via can land on F.Cu copper that is only
  dropped today because nothing connects it; the final fill (islands removed) keeps it.

  1. Edge ring: one via about every RING_PITCH mm on a ring RING_OFFSET in from the board edge
     (lab: no copper within 2 mm of the edge, so the via's 0.65 mm radius puts its centre at
     least 2.65 mm in). Where the ring is blocked (connectors, labels) the nearest free spot
     within SEARCH mm is used; if there is none the spot is skipped.
  2. Top-ups: every F.Cu pour region (islands the pour would otherwise drop included) of MIN_REGION mm2 or more gets at least 2 vias, plus one
     per PER_VIA mm2 (lab: "several vias" on a large island, to avoid ground loops), each
     placed as far as possible from the vias already in that region.

Safe to rerun: it replaces the "GND stitching" group it made last time and leaves everything
else alone. Zones are refilled and the board saved. Positions are reported in KiCad's own
(page) coordinates, as the status bar shows them.
"""
import math
import os
import sys

import pcbnew

MM = pcbnew.FromMM
REMOVE_ONLY = "--remove-only" in sys.argv
_args = [a for a in sys.argv[1:] if a != "--remove-only"]
BOARD_FILE = _args[0] if _args else "radar_pcb.kicad_pcb"

OX, OY, SIZE = 109.0, 72.0, 50.0
VIA_DIA, VIA_DRILL = 1.3, 0.5
GROUP_NAME = "GND stitching"
RING_OFFSET = 3.2       # via centre from the board edge
RING_PITCH = 5.0
SEARCH = 2.5            # how far a blocked ring spot may move
STEP = 0.1              # search grid
INSIDE = VIA_DIA / 2 + 0.2      # via edge at least 0.2 mm inside the fill on both layers
PAD_GAP = 0.5           # via edge to any pad's copper
VIA_SPACING = 3.0       # via centre to any other via centre
MIN_REGION = 5.0        # mm2: smaller F.Cu slivers are left alone
PER_VIA = 60.0          # mm2 of F.Cu region per extra via


def at(x, y):
    return pcbnew.VECTOR2I(MM(OX + x), MM(OY + y))


def page(v):
    return pcbnew.ToMM(v.x), pcbnew.ToMM(v.y)


def remove_previous(board):
    old = []
    for g in list(board.Groups()):
        if g.GetName() == GROUP_NAME:
            old.extend(list(g.GetItems()))
            old.append(g)
    for item in old:
        board.Remove(item)
    return old                     # caller keeps these alive (see phase1_setup.py)


def fills(board, keep_islands=False):
    """{layer: GND fill as a SHAPE_POLY_SET with separate outlines per region}

    keep_islands: fill as if unconnected islands were kept, to find spots where a via
    would save copper the pour otherwise drops (lab: connect islands with vias)."""
    for z in board.Zones():
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER if keep_islands
                               else pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    out = {}
    for z in board.Zones():
        if z.GetNetname() == "GND":
            f = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(z.GetLayer()))
            f.Unfracture()
            out[z.GetLayer()] = f
    return out


class Sites:
    """Where a stitching via may go, given the current fills and copper."""

    def __init__(self, board):
        self.board = board
        f = fills(board, keep_islands=True)
        self.fill_f = f[pcbnew.F_Cu]
        self.inner = []
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            s = pcbnew.SHAPE_POLY_SET(f[layer])
            s.Deflate(MM(INSIDE), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
            self.inner.append(s)
        self.pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
        self.courtyards = []
        for fp in board.GetFootprints():
            for layer in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
                c = fp.GetCourtyard(layer)
                if c.OutlineCount():
                    self.courtyards.append(c)
        self.silk = []
        for item in board.GetDrawings():
            if item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                self.silk.append(item.GetBoundingBox())
        for fp in board.GetFootprints():
            for item in list(fp.GraphicalItems()) + [fp.Reference(), fp.Value()]:
                if item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                    self.silk.append(item.GetBoundingBox())
        self.vias = [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]

    def ok(self, p):
        if not all(s.Contains(p) for s in self.inner):
            return False
        r = MM(VIA_DIA / 2)
        for v in self.vias:
            if math.hypot(v.x - p.x, v.y - p.y) < MM(VIA_SPACING):
                return False
        for pad in self.pads:
            bb = pad.GetBoundingBox()
            dx = max(bb.GetLeft() - p.x, 0, p.x - bb.GetRight())
            dy = max(bb.GetTop() - p.y, 0, p.y - bb.GetBottom())
            if math.hypot(dx, dy) < r + MM(PAD_GAP):
                return False
        for c in self.courtyards:
            if c.Collide(p, r):
                return False
        for bb in self.silk:
            dx = max(bb.GetLeft() - p.x, 0, p.x - bb.GetRight())
            dy = max(bb.GetTop() - p.y, 0, p.y - bb.GetBottom())
            if math.hypot(dx, dy) < r:
                return False
        return True


def add_via(board, group, p):
    v = pcbnew.PCB_VIA(board)
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetPosition(p)
    v.SetWidth(MM(VIA_DIA))
    v.SetDrill(MM(VIA_DRILL))
    v.SetNet(board.FindNet("GND"))
    board.Add(v)
    group.AddItem(v)
    return v


def ring_targets():
    """Points every ~RING_PITCH mm round the ring, corners included, board mm."""
    lo, hi = RING_OFFSET, SIZE - RING_OFFSET
    side = hi - lo
    n = max(1, round(side / RING_PITCH))
    pts = []
    for i in range(n):
        t = lo + side * i / n
        pts += [(t, lo), (hi, t), (SIZE - t, hi), (lo, SIZE - t)]
    return pts


def nearest_ok(sites, x, y):
    """Nearest allowed site to (x, y) within SEARCH, kept at or inside the ring."""
    best = None
    k = int(SEARCH / STEP)
    for i in range(-k, k + 1):
        for j in range(-k, k + 1):
            d = math.hypot(i, j) * STEP
            if d > SEARCH or (best and d >= best[0]):
                continue
            px, py = x + i * STEP, y + j * STEP
            if min(px, py, SIZE - px, SIZE - py) < RING_OFFSET - 0.01:
                continue
            p = at(px, py)
            if sites.ok(p):
                best = (d, p)
    return best[1] if best else None


def region_list(fill):
    out = []
    for i in range(fill.OutlineCount()):
        r = pcbnew.SHAPE_POLY_SET()
        r.AddOutline(fill.Outline(i))
        for j in range(fill.HoleCount(i)):
            r.AddHole(fill.Hole(i, j))
        out.append((abs(r.Area()) / 1e12, r))
    return out


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    old = remove_previous(board)   # noqa: F841 (kept alive until exit)
    if REMOVE_ONLY:
        fills(board)
        if not pcbnew.SaveBoard(BOARD_FILE, board):
            sys.exit("SaveBoard failed")
        print("Removed %d stitching via(s); placed none. Saved %s"
              % (sum(1 for i in old if i.GetClass() == "PCB_VIA"), BOARD_FILE))
        sys.stdout.flush()
        os._exit(0)
    group = pcbnew.PCB_GROUP(board)
    group.SetName(GROUP_NAME)
    board.Add(group)
    placed, skipped = [], []

    # 1. Edge ring
    sites = Sites(board)
    for x, y in ring_targets():
        p = nearest_ok(sites, x, y)
        if p is None:
            skipped.append((OX + x, OY + y))
            continue
        add_via(board, group, p)
        sites.vias.append(p)
        placed.append(("edge", p))

    # 2. Top-ups for F.Cu regions with too few vias (refill first: the ring changed the pour)
    sites = Sites(board)
    gnd_vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    for area, region in region_list(sites.fill_f):
        if area < MIN_REGION:
            continue
        # an island nothing reaches yet counts as having no via (the next fill would drop it)
        have = [v.GetPosition() for v in gnd_vias if region.Contains(v.GetPosition())]
        want = max(2, 1 + math.ceil(area / PER_VIA))
        bb = region.BBox()
        cands = []
        x = bb.GetLeft()
        while x <= bb.GetRight():
            y = bb.GetTop()
            while y <= bb.GetBottom():
                p = pcbnew.VECTOR2I(x, y)
                if region.Contains(p) and sites.ok(p):
                    cands.append(p)
                y += MM(STEP * 2)
            x += MM(STEP * 2)
        while len(have) < want and cands:
            def score(c):
                return min((math.hypot(c.x - h.x, c.y - h.y) for h in have), default=0)
            c = max(cands, key=score) if have else min(
                cands, key=lambda c: math.hypot(c.x - bb.Centre().x, c.y - bb.Centre().y))
            add_via(board, group, c)
            sites.vias.append(c)
            have.append(c)
            placed.append(("region %.0f mm2" % area, c))
            cands = [k for k in cands if sites.ok(k)]

    fills(board)
    if not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")
    print("Placed %d stitching via(s) (KiCad page coordinates):" % len(placed))
    for why, p in placed:
        print("  (%7.2f, %7.2f)  %s" % (*page(p), why))
    for x, y in skipped:
        print("  skipped ring spot near (%.2f, %.2f): no room" % (x, y))
    print("Saved", BOARD_FILE)
    sys.stdout.flush()
    os._exit(0)                    # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
