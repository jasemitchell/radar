"""Rebuild only the "GND fan-out" group from phase3_zones.VIAS, leaving the zones, your
tracks and the stitching vias alone. Use after changing VIAS once the board is routed
(rerunning phase3_zones.py would also replace the zones).

Run with KiCad's bundled Python (KiCad must not have the board open):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/regen_fanout.py [radar_pcb.kicad_pcb] [--count-changed]

Refuses to run if the group does not hold exactly one via per VIAS entry (so a via you
moved or added by hand is never silently replaced), unless --count-changed says VIAS gained
or lost an entry on purpose; then the vias that go and come are listed. Prints any stub not
at 0/45/90 degrees.
"""
import math
import os
import sys

import pcbnew

COUNT_CHANGED = "--count-changed" in sys.argv
sys.argv = [a for a in sys.argv if a != "--count-changed"][:2]
import phase3_zones as p3          # noqa: E402 (reads BOARD_FILE from argv)


def main():
    board = pcbnew.LoadBoard(p3.BOARD_FILE)
    groups = [g for g in board.Groups() if g.GetName() == p3.GROUP_NAME]
    if len(groups) != 1:
        sys.exit("expected one '%s' group, found %d" % (p3.GROUP_NAME, len(groups)))
    old = list(groups[0].GetItems())
    n_via = sum(1 for i in old if i.GetClass() == "PCB_VIA")
    if n_via != len(p3.VIAS) and not COUNT_CHANGED:
        sys.exit("group has %d vias, VIAS has %d: check by hand first" % (n_via, len(p3.VIAS)))
    def page(v):
        return "(%.2f, %.2f)" % (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
    before = {page(i.GetPosition()) for i in old if i.GetClass() == "PCB_VIA"}
    after = {page(p3.at(x, y)) for (x, y), _ in p3.VIAS}
    for item in old:
        board.Remove(item)
    board.Remove(groups[0])

    gnd = board.FindNet("GND")
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    group = pcbnew.PCB_GROUP(board)
    group.SetName(p3.GROUP_NAME)
    board.Add(group)
    bent = []
    for (x, y), pads in p3.VIAS:
        via = p3.add_via(board, x, y, gnd)
        group.AddItem(via)
        for entry in pads:
            ref, num, bends = entry[:3]
            width = entry[3] if len(entry) > 3 else p3.STUB_W
            pad = fps[ref].FindPadByNumber(num)
            if pad.GetNetname() != "GND":
                sys.exit("%s pad %s is %s, not GND" % (ref, num, pad.GetNetname()))
            pts = [pad.GetPosition()] + [p3.at(*b) for b in bends] + [via.GetPosition()]
            for a, b in zip(pts, pts[1:]):
                group.AddItem(p3.add_track(board, a, b, width, gnd))
                dx, dy = abs(pcbnew.ToMM(b.x - a.x)), abs(pcbnew.ToMM(b.y - a.y))
                if math.hypot(dx, dy) > 0.02 and not (dx < 0.005 or dy < 0.005 or abs(dx - dy) < 0.005):
                    bent.append("%s.%s (%.2f, %.2f)->(%.2f, %.2f)" % (ref, num, *map(pcbnew.ToMM, (a.x, a.y, b.x, b.y))))
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(p3.BOARD_FILE, board):
        sys.exit("SaveBoard failed")
    if before != after:
        print("Vias removed (page coordinates): %s" % (", ".join(sorted(before - after)) or "none"))
        print("Vias added   (page coordinates): %s" % (", ".join(sorted(after - before)) or "none"))
    print("Rebuilt '%s': %d vias; stubs off 0/45/90 degrees: %s"
          % (p3.GROUP_NAME, len(p3.VIAS), ", ".join(bent) or "none"))
    sys.stdout.flush()
    os._exit(0)                    # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
