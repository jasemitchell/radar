"""Keep F.Cu copper out from under the ICs: one rule area per IC body (U1, U2, U3) on F.Cu that
allows no pour, no tracks and no vias. Pads are allowed; B.Cu under the ICs is untouched.

The lab technician (2026-12-08): no top-layer tracks under ICs, because a solder bridge under a
hand-soldered part can't be seen or reached. The GND pour counts too, so it stays out as well,
and DRC now flags any track or via that strays under a body.

Run with KiCad's bundled Python from the project folder (KiCad must be closed):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/ic_keepouts.py [radar_pcb.kicad_pcb]

The body is the bounding box of the footprint's F.Fab drawing. Safe to rerun: rule areas it
made before (named "No F.Cu under Un") are replaced. Zones are refilled and the board saved.
"""
import os
import sys

import pcbnew

BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"
ICS = ["U1", "U2", "U3"]
NAME = "No F.Cu under %s"


def body_box(fp):
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.F_Fab:
            bb = g.GetBoundingBox()
            xs += [bb.GetLeft(), bb.GetRight()]
            ys += [bb.GetTop(), bb.GetBottom()]
    if not xs:
        sys.exit("%s has no F.Fab drawing" % fp.GetReference())
    return min(xs), min(ys), max(xs), max(ys)


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    names = {NAME % ref for ref in ICS}
    old = [z for z in board.Zones() if z.GetIsRuleArea() and z.GetZoneName() in names]
    for z in old:
        board.Remove(z)
    for ref in ICS:
        x0, y0, x1, y1 = body_box(fps[ref])
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetZoneName(NAME % ref)
        z.SetLayer(pcbnew.F_Cu)
        z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            z.AppendCorner(pcbnew.VECTOR2I(x, y), -1)
        board.Add(z)
        print("%s: rule area (%.2f, %.2f) - (%.2f, %.2f) page mm" % ((NAME % ref,) + tuple(
            pcbnew.ToMM(v) for v in (x0, y0, x1, y1))))
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill([z for z in board.Zones() if not z.GetIsRuleArea()])
    if not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")
    print("Replaced %d, saved %s" % (len(old), BOARD_FILE))
    sys.stdout.flush()
    os._exit(0)                     # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
