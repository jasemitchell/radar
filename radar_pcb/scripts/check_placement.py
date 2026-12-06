"""Placement checks for Phase 2: I/Q mirror symmetry and part-to-pin distances.

Run with KiCad's bundled Python from the project folder:

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/check_placement.py [radar_pcb.kicad_pcb]

Distances are reported two ways, in mm: centre (pad centre to pin centre) and gap
(pad edge to pin pad edge, roughly the copper track needed). Limits apply to the gap. Courtyard overlaps are checked by DRC
(scripts/snapshot.sh). Exit status 1 if any check fails.
"""
import math
import os
import sys

import pcbnew

BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"
OX = 109.0
CENTRE_X = 25.0
SYMMETRY_TOL = 0.5

# I part -> Q part
PAIRS = [("R1", "R6"), ("C1", "C5"), ("R2", "R7"), ("C2", "C6"), ("R3", "R8"), ("C3", "C7"),
         ("R4", "R9"), ("C4", "C9"), ("R5", "R10"), ("R13", "R14"), ("C14", "C13")]

# (what, part, op-amp pin, limit mm). The part's pad on the same net as the pin is measured.
DISTANCES = [
    ("I st1 feedback to OUTA", "R3", "1", 3.0), ("I st1 feedback to -INA", "R3", "2", 3.0),
    ("I st1 feedback to OUTA", "C2", "1", 3.0), ("I st1 feedback to -INA", "C2", "2", 3.0),
    ("I st2 feedback to OUTB", "R5", "7", 3.0), ("I st2 feedback to -INB", "R5", "6", 3.0),
    ("I st2 feedback to OUTB", "C4", "7", 3.0), ("I st2 feedback to -INB", "C4", "6", 3.0),
    ("Q st1 feedback to OUTD", "R8", "14", 3.0), ("Q st1 feedback to -IND", "R8", "13", 3.0),
    ("Q st1 feedback to OUTD", "C6", "14", 3.0), ("Q st1 feedback to -IND", "C6", "13", 3.0),
    ("Q st2 feedback to OUTC", "R10", "8", 3.0), ("Q st2 feedback to -INC", "R10", "9", 3.0),
    ("Q st2 feedback to OUTC", "C9", "8", 3.0), ("Q st2 feedback to -INC", "C9", "9", 3.0),
    # R2/R7: accepted exception. The input has to reach pin 2 (13) down the inside of U1's
    # row, because pin 1's (14's) output leaves down the outside and the two can't cross on
    # F.Cu. About 5 mm of track on a virtual-ground node, over solid plane; the alternative is
    # a B.Cu hop that slots the plane under each input.
    ("I st1 input R to -INA", "R2", "2", 4.0), ("I st2 input R to -INB", "R4", "6", 3.0),
    ("Q st1 input R to -IND", "R7", "13", 4.0), ("Q st2 input R to -INC", "R9", "9", 3.0),
    ("U1 decoupling to VDD", "C8", "4", 2.0),
]
# (what, part, other footprint, its pad, limit)
OTHER_DISTANCES = [
    ("LDO input cap to U2 VIN/EN", "C11", "U2", ("1", "3"), 2.0),
    ("LDO output cap to U2 VOUT", "C12", "U2", ("5",), 2.0),
    ("K-LC5 100n to J2 VCC", "C16", "J2", ("2",), 4.0),
    ("K-LC5 10u to J2 VCC", "C15", "J2", ("2",), 7.0),
]


def xy(item):
    p = item.GetPosition()
    return pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def gap(a, b):
    """Edge-to-edge distance between two pads' bounding boxes."""
    ba, bb = a.GetBoundingBox(), b.GetBoundingBox()
    dx = max(0, max(ba.GetLeft(), bb.GetLeft()) - min(ba.GetRight(), bb.GetRight()))
    dy = max(0, max(ba.GetTop(), bb.GetTop()) - min(ba.GetBottom(), bb.GetBottom()))
    return pcbnew.ToMM(int(math.hypot(dx, dy)))


def pad_on_net(fp, net):
    pads = [p for p in fp.Pads() if p.GetNetname() == net]
    return pads[0] if pads else None


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    axis = OX + CENTRE_X
    ok = True

    print("Mirror symmetry about x = %.2f mm (board), tolerance %.1f mm" % (CENTRE_X, SYMMETRY_TOL))
    print("  %-4s %-4s %16s %16s %9s %9s" % ("I", "Q", "I at (x, y)", "Q at (x, y)", "centre", "worst pad"))
    for i_ref, q_ref in PAIRS:
        i, q = fps[i_ref], fps[q_ref]
        ix, iy = xy(i)
        qx, qy = xy(q)
        centre_err = dist((2 * axis - ix, iy), (qx, qy))
        pad_err = max(dist((2 * axis - xy(p)[0], xy(p)[1]), xy(q.FindPadByNumber(p.GetNumber())))
                      for p in i.Pads())
        bad = max(centre_err, pad_err) > SYMMETRY_TOL
        ok &= not bad
        print("  %-4s %-4s  (%6.2f, %6.2f)  (%6.2f, %6.2f) %9.3f %9.3f %s"
              % (i_ref, q_ref, ix - OX, iy - 72, qx - OX, qy - 72, centre_err, pad_err, "FAIL" if bad else "ok"))

    print("\nDistances: centre = pad centre to pin centre, gap = pad edge to pin pad edge (limit applies)")
    u1 = fps["U1"]
    for what, ref, pin, limit in DISTANCES:
        target = u1.FindPadByNumber(pin)
        pad = pad_on_net(fps[ref], target.GetNetname())
        if pad is None:
            print("  %-26s %-4s no pad on %s  FAIL" % (what, ref, target.GetNetname()))
            ok = False
            continue
        d, g = dist(xy(pad), xy(target)), gap(pad, target)
        ok &= g <= limit
        print("  %-26s %-4s pad %s to U1.%-2s centre %5.2f  gap %5.2f  (limit %.1f) %s"
              % (what, ref, pad.GetNumber(), pin, d, g, limit, "ok" if g <= limit else "FAIL"))
    for what, ref, other, pins, limit in OTHER_DISTANCES:
        results = []
        for pin in pins:
            target = fps[other].FindPadByNumber(pin)
            pad = pad_on_net(fps[ref], target.GetNetname())
            results.append((gap(pad, target), dist(xy(pad), xy(target)), pad.GetNumber(), pin))
        g, d, padnum, pin = min(results)
        ok &= g <= limit
        print("  %-26s %-4s pad %s to %s.%-2s centre %5.2f  gap %5.2f  (limit %.1f) %s"
              % (what, ref, padnum, other, pin, d, g, limit, "ok" if g <= limit else "FAIL"))

    print("\nGND vias next to SMD ground pads: added in Phase 3.")
    print("\nRESULT:", "all checks pass" if ok else "some checks FAIL")
    sys.stdout.flush()
    os._exit(0 if ok else 1)


if __name__ == "__main__":
    main()
