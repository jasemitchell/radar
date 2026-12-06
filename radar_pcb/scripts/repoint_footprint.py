"""Point one footprint on the board at a radar_local copy, in place.

Run with KiCad's bundled Python (KiCad must not have the board open):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/repoint_footprint.py BOARD REF NAME

e.g. scripts/repoint_footprint.py radar_pcb.kicad_pcb U2 SOT-23-5_Pads0.55mm

For a radar_local copy that differs from its stock footprint only in pad size: each pad
takes the library pad's size, and the footprint its library ID and description. Position,
rotation, nets and tracks stay as they are. Refuses if the pad numbers or pad positions
differ from the library's. Then change the symbol's Footprint field in the schematic to
the same radar_local name, or DRC's schematic parity check reports a mismatch.
"""
import os
import sys

import pcbnew

LIB = "radar_local"


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    board_file, ref, name = sys.argv[1:]
    lib_dir = os.path.join(os.path.dirname(os.path.abspath(board_file)), LIB + ".pretty")
    lib = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP).FootprintLoad(lib_dir, name)
    if lib is None:
        sys.exit("No %s:%s in %s" % (LIB, name, lib_dir))
    board = pcbnew.LoadBoard(board_file)
    fp = board.FindFootprintByReference(ref)
    if fp is None:
        sys.exit("No %s on the board" % ref)
    lib_pads = {p.GetNumber(): p for p in lib.Pads()}
    if sorted(lib_pads) != sorted(p.GetNumber() for p in fp.Pads()):
        sys.exit("pad numbers differ: use Update Footprint in KiCad instead")
    for p in fp.Pads():
        q = lib_pads[p.GetNumber()]
        if p.GetFPRelativePosition() != q.GetPosition():
            sys.exit("pad %s is in a different place in %s: use Update Footprint in KiCad" % (p.GetNumber(), name))
        s = p.GetSize(pcbnew.F_Cu)
        before = (pcbnew.ToMM(s.x), pcbnew.ToMM(s.y))        # copy: GetSize is a live reference
        p.SetSize(pcbnew.F_Cu, q.GetSize(pcbnew.F_Cu))
        print("  %s pad %s: %.3f x %.3f -> %.3f x %.3f mm" % (ref, p.GetNumber(), *before, *map(pcbnew.ToMM, (
            q.GetSize(pcbnew.F_Cu).x, q.GetSize(pcbnew.F_Cu).y))))
    old_id = "%s:%s" % (fp.GetFPID().GetLibNickname(), fp.GetFPID().GetLibItemName())
    fp.SetFPID(pcbnew.LIB_ID(LIB, name))
    fp.SetLibDescription(lib.GetLibDescription())
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(board_file, board):
        sys.exit("SaveBoard failed")
    print("%s: %s -> %s:%s" % (ref, old_id, LIB, name))
    sys.stdout.flush()
    os._exit(0)                    # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
