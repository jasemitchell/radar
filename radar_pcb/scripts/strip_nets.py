"""Delete every track and via on the named nets, so they can be routed again by hand.

Run with KiCad's bundled Python (KiCad must not have the board open):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/strip_nets.py BOARD NET [NET ...]

e.g. scripts/strip_nets.py radar_pcb.kicad_pcb "/3.3 V" "Net-(U1A-+)" /I_IN_first /Q_IN_first

Nothing else is touched. Zones are refilled so the saved board matches. Commit first:
git is the undo.
"""
import os
import sys

import pcbnew


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    board_file, nets = sys.argv[1], sys.argv[2:]
    board = pcbnew.LoadBoard(board_file)
    known = {str(n) for n in board.GetNetsByName().keys()}
    missing = [n for n in nets if n not in known]
    if missing:
        sys.exit("No such net(s): %s" % ", ".join(missing))

    doomed = [t for t in board.GetTracks() if t.GetNetname() in nets]
    counts = {}
    for t in doomed:
        k = (t.GetNetname(), "via" if t.GetClass() == "PCB_VIA" else pcbnew.LayerName(t.GetLayer()))
        counts[k] = counts.get(k, 0) + 1
    for t in doomed:
        board.Remove(t)            # `doomed` keeps the wrappers alive (see phase1_setup.py)
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(board_file, board):
        sys.exit("SaveBoard failed")
    for (net, what), n in sorted(counts.items()):
        print("  removed %3d %-5s on %s" % (n, what, net))
    print("Removed %d items; saved %s" % (len(doomed), board_file))
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
