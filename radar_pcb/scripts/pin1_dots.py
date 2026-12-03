"""Put back the U1 and U2 pin-1 dots (F.Cu) on a routed board, without touching anything else.

The lab wants each IC's orientation marked in copper. phase2_place.py adds the dots too, but
it also re-places every footprint, so it must not be rerun once the board is routed.

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/pin1_dots.py [radar_pcb.kicad_pcb]

Positions come from DOTS in phase2_place.py. A dot already within 0.1 mm is left as it is.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase2_place import DOTS, OX, OY, add_dot  # noqa: E402

BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    have = []
    for d in board.GetDrawings():
        if d.GetClass() == "PCB_SHAPE" and d.GetLayer() == pcbnew.F_Cu and d.GetShape() == pcbnew.SHAPE_T_CIRCLE:
            c = d.GetCenter()
            have.append((pcbnew.ToMM(c.x) - OX, pcbnew.ToMM(c.y) - OY))
    added = 0
    for x, y in DOTS:
        if any(abs(x - hx) < 0.1 and abs(y - hy) < 0.1 for hx, hy in have):
            print("dot at (%.2f, %.2f) already there" % (x, y))
            continue
        add_dot(board, x, y)
        added += 1
        print("added dot at (%.2f, %.2f)" % (x, y))
    if added and not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
