"""Put the U1, U2 and U3 pin-1 dots (F.Cu) where DOTS in phase2_place.py says, on a routed board.

The lab wants each IC's orientation marked in copper. phase2_place.py adds the dots too, but
it also re-places every footprint, so it must not be rerun once the board is routed. This
touches only the dots: a copper circle within 3 mm of an IC's pin 1 that is not at its DOTS
position is moved there, a missing dot is added, and any net KiCad gave a dot (it does when
a track touches one) is cleared. Zones are refilled if anything changed.

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/pin1_dots.py [radar_pcb.kicad_pcb]
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase2_place import DOTS, OX, OY, add_dot, at  # noqa: E402

BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"
ICS = ["U1", "U2", "U3"]            # same order as DOTS
NEAR = 3.0


def bxy(v):
    return pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    circles = [d for d in board.GetDrawings()
               if d.GetClass() == "PCB_SHAPE" and d.GetLayer() == pcbnew.F_Cu and d.GetShape() == pcbnew.SHAPE_T_CIRCLE]
    changed = False
    for ref, (x, y) in zip(ICS, DOTS):
        before = changed
        pin1 = bxy(fps[ref].FindPadByNumber("1").GetPosition())
        near = [c for c in circles if math.dist(bxy(c.GetCenter()), pin1) <= NEAR]
        if not near:
            add_dot(board, x, y)
            print("%s: added dot at (%.2f, %.2f)" % (ref, x, y))
            changed = True
            continue
        dot = near[0]
        if math.dist(bxy(dot.GetCenter()), (x, y)) > 0.01:
            r = pcbnew.ToMM(dot.GetRadius())
            print("%s: moved dot (%.2f, %.2f) -> (%.2f, %.2f)" % ((ref,) + bxy(dot.GetCenter()) + (x, y)))
            dot.SetCenter(at(x, y))
            dot.SetEnd(at(x + r, y))
            changed = True
        if dot.GetNetCode() != 0:
            print("%s: dot was on net %s; cleared" % (ref, dot.GetNetname()))
            dot.SetNetCode(0)
            changed = True
        if changed == before:
            print("%s: dot already at (%.2f, %.2f)" % (ref, x, y))
    if changed:
        board.BuildConnectivity()
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())      # the pour must clear the moved dot
        if not pcbnew.SaveBoard(BOARD_FILE, board):
            sys.exit("SaveBoard failed")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
