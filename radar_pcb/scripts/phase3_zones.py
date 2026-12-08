"""Phase 3: GND pours on both layers and a GND via next to every SMD ground pad.

Run with KiCad's bundled Python (KiCad must not have the board open):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/phase3_zones.py [radar_pcb.kicad_pcb]

Pours: one GND zone on B.Cu (the plane) and one on F.Cu, both 2 mm in from the board edge
(lab: no copper within 2 mm of the edge), 1 mm from other nets (lab "copper pour spacing";
the brief's 0.5 mm is below that), thermal reliefs, islands always removed. Through-hole GND
pins connect to the B.Cu plane only (DRC rule "THT pads: B.Cu plane only"), with square spokes.

Vias: 0.5 mm hole, 1.3 mm pad (the lab technician's size; the ELEC0008 sheet said 0.8/1.6). Each SMD GND pad gets one within 1 mm (via edge to
pad edge) and a short GND track to it, so the pad reaches the plane even where the 1 mm pour
clearance keeps the F.Cu pour away. The positions leave room for the routes Phase 2 planned
(see that commit's message). No stitching vias yet: those come in Phase 4, after routing.

Safe to rerun: it replaces the two zones and the "GND fan-out" group it made last time,
and leaves everything else (your tracks) alone.
"""
import math
import os
import re
import sys

import pcbnew

MM = pcbnew.FromMM
BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"

OX, OY, SIZE = 109.0, 72.0, 50.0
EDGE_KEEPOUT = 2.0
ZONE_CLEARANCE = 1.0
ZONE_MIN_WIDTH = 0.4          # no pour slivers thinner than the lab's minimum track
THERMAL_GAP, THERMAL_SPOKE = 0.5, 0.5
VIA_DIA, VIA_DRILL = 1.3, 0.5
STUB_W = 0.5                  # GND (Power class) track width
GROUP_NAME = "GND fan-out"
ZONE_NAMES = {pcbnew.B_Cu: "GND B.Cu", pcbnew.F_Cu: "GND F.Cu"}
FANOUT_LIMIT = 1.0            # via edge to pad edge

# GND vias: (x, y) board mm -> the pads it serves, and the GND tracks from each pad
# (points from the pad centre to the via; extra points make a bend). Width STUB_W unless given.
# Every stub runs at 0, 45 or 90 degrees (lab: horizontal, vertical or 45-degree tracks).
VIAS = [
    # C16/C15 (K-LC5 supply caps): one via between their GND pads, 0.6 mm clear of the 3.3 V
    # pads; each stub leaves its pad straight, then 45 degrees in to the via
    ((23.9, 9.625), [("C16", "2", [(24.225, 9.3)]), ("C15", "2", [(24.225, 9.95)])]),
    # R1/R6 (input loads): straight below the GND pad
    ((19.5, 12.13), [("R1", "2", [])]),
    ((30.5, 12.13), [("R6", "2", [])]),
    # C8 (U1 decoupling): straight below the GND pad, inside the bias U under U1
    ((25.93, 33.6), [("C8", "2", [])]),
    # U1 pin 11 (VSS, a surface-mount pad now): straight out to the right
    ((30.2, 23.67), [("U1", "11", [])]),
    # C14 + R12: right of C14 (I_OUT runs round C14's left side to J4); C13 is the mirror
    ((22.5, 40.625), [("C14", "2", []), ("R12", "2", [(23.0, 40.125)])]),
    ((27.5, 40.625), [("C13", "2", [])]),
    # C10 (bias node cap): below its GND pad
    ((25.0, 40.27), [("C10", "2", [])]),
    # Power block
    ((38.82, 44.175), [("C11", "1", [])]),
    ((44.72, 42.175), [("C12", "2", [])]),
    # U2 pin 2: inside the EN-VIN loop. Pins 1 and 3 sit 0.35 mm either side, so the track
    # is 0.4 mm and leaves the pad straight before turning 45 degrees to the via.
    ((37.1, 40.7), [("U2", "2", [(38.0, 41.6)], 0.4)]),
]


def at(x, y):
    return pcbnew.VECTOR2I(MM(OX + x), MM(OY + y))


def board_xy(v):
    return pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY


def remove_previous(board):
    old = []
    for z in list(board.Zones()):
        if z.GetZoneName() in ZONE_NAMES.values():
            old.append(z)
    for g in list(board.Groups()):
        if g.GetName() == GROUP_NAME:
            old.extend(list(g.GetItems()))
            old.append(g)
    for item in old:
        board.Remove(item)
    return old                     # caller keeps these alive (see phase1_setup.py)


def add_zone(board, layer, gnd):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNetCode(gnd.GetNetCode())
    z.SetZoneName(ZONE_NAMES[layer])
    lo, hi = EDGE_KEEPOUT, SIZE - EDGE_KEEPOUT
    ol = z.Outline()
    ol.NewOutline()
    for x, y in ((lo, lo), (hi, lo), (hi, hi), (lo, hi)):
        p = at(x, y)
        ol.Append(p.x, p.y)
    z.SetLocalClearance(MM(ZONE_CLEARANCE))
    z.SetMinThickness(MM(ZONE_MIN_WIDTH))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(MM(THERMAL_GAP))
    z.SetThermalReliefSpokeWidth(MM(THERMAL_SPOKE))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(z)
    return z


def add_via(board, x, y, gnd):
    v = pcbnew.PCB_VIA(board)
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetPosition(at(x, y))
    v.SetWidth(MM(VIA_DIA))
    v.SetDrill(MM(VIA_DRILL))
    v.SetNet(gnd)
    board.Add(v)
    return v


def add_track(board, a, b, width, gnd):
    t = pcbnew.PCB_TRACK(board)
    t.SetLayer(pcbnew.F_Cu)
    t.SetStart(a)
    t.SetEnd(b)
    t.SetWidth(MM(width))
    t.SetNet(gnd)
    board.Add(t)
    return t


def natural_key(ref):
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def pad_gap(pad, via):
    """Via copper edge to pad copper edge (bounding box), mm; 0 if they touch."""
    bb = pad.GetBoundingBox()
    c = via.GetPosition()
    dx = max(bb.GetLeft() - c.x, 0, c.x - bb.GetRight())
    dy = max(bb.GetTop() - c.y, 0, c.y - bb.GetBottom())
    return max(0.0, pcbnew.ToMM(int(math.hypot(dx, dy))) - VIA_DIA / 2)


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    old = remove_previous(board)   # noqa: F841 (kept alive until exit)
    gnd = board.FindNet("GND")
    fps = {f.GetReference(): f for f in board.GetFootprints()}

    group = pcbnew.PCB_GROUP(board)
    group.SetName(GROUP_NAME)
    board.Add(group)
    served = {}
    for (x, y), pads in VIAS:
        via = add_via(board, x, y, gnd)
        group.AddItem(via)
        for entry in pads:
            ref, num, bends = entry[:3]
            width = entry[3] if len(entry) > 3 else STUB_W
            pad = fps[ref].FindPadByNumber(num)
            if pad.GetNetname() != "GND":
                sys.exit("%s pad %s is %s, not GND" % (ref, num, pad.GetNetname()))
            pts = [pad.GetPosition()] + [at(*b) for b in bends] + [via.GetPosition()]
            for a, b in zip(pts, pts[1:]):
                group.AddItem(add_track(board, a, b, width, gnd))
            served[(ref, num)] = (via, pad_gap(pad, via))

    # Round pads default to 45-degree spokes, which run into the neighbouring pin's 1 mm
    # clearance at 2.54 mm pitch: square them up so the B.Cu plane reaches the pin.
    # (make_local_footprints.py does the same in radar_local, so it survives a footprint update.)
    for f in fps.values():
        for pad in f.Pads():
            if pad.GetNetname() == "GND" and pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                pad.SetThermalSpokeAngleDegrees(90)

    zones = [add_zone(board, layer, gnd) for layer in (pcbnew.B_Cu, pcbnew.F_Cu)]
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")

    # Report: every SMD GND pad and its via
    ok = True
    print("SMD GND pads -> fan-out via (via edge to pad edge, limit %.1f mm)" % FANOUT_LIMIT)
    for ref in sorted(fps, key=natural_key):
        for pad in fps[ref].Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            hit = served.get((ref, pad.GetNumber()))
            if hit is None:
                ok = False
                print("  %-4s pad %s  NO VIA" % (ref, pad.GetNumber()))
                continue
            via, g = hit
            good = g <= FANOUT_LIMIT
            ok &= good
            print("  %-4s pad %s  via at (%5.2f, %5.2f)  gap %.2f  %s"
                  % (ref, pad.GetNumber(), *board_xy(via.GetPosition()), g, "ok" if good else "FAIL"))
    for z in zones:
        area = z.GetFilledArea() / 1e12 if hasattr(z, "GetFilledArea") else float("nan")
        print("%s: %d filled region(s), %.0f mm2" % (z.GetZoneName(), z.GetFilledPolysList(z.GetLayer()).OutlineCount(), area))
    print("Saved", BOARD_FILE)
    sys.stdout.flush()
    os._exit(0 if ok else 1)       # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
