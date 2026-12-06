"""Replace one part's footprint on the board with another library footprint.

Run with KiCad's bundled Python (KiCad must not have the board open):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/swap_footprint.py BOARD REF LIBRARY:NAME

e.g. scripts/swap_footprint.py radar_pcb.kicad_pcb U1 radar_local:SOIC-14_3.9x8.7mm_P1.27mm_Pad1.75x0.6mm

What "Update PCB from Schematic" does for a changed Footprint field, without touching anything
else: the new footprint takes the old one's place and keeps its link to the schematic symbol
(path, sheet), reference, value, the schematic fields (Datasheet, Description), and the net
of every pad, matched by pad number. It goes on with the old origin and rotation; place it
afterwards (scripts/phase2_place.py). The two footprints must have the same pad numbers.
Library "radar_local" is this project's radar_local.pretty; any other name is a stock KiCad
library. Tracks are left alone: strip the part's nets first (scripts/strip_nets.py) if its
pads move. Zones are refilled and the board saved.

The schematic's Footprint field must say the same LIBRARY:NAME, or the schematic parity
check reports a mismatch.
"""
import os
import sys

import pcbnew

STOCK = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
LOCAL = "radar_local"
SCHEMATIC_FIELDS = ("Datasheet", "Description")


def load(lib, name):
    path = os.path.abspath(LOCAL + ".pretty") if lib == LOCAL else os.path.join(STOCK, lib + ".pretty")
    fp = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP).FootprintLoad(path, name)
    if fp is None:
        sys.exit("Not found: %s:%s (%s)" % (lib, name, path))
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def main():
    if len(sys.argv) != 4 or ":" not in sys.argv[3]:
        sys.exit(__doc__)
    board_file, ref, lib_name = sys.argv[1:]
    lib, name = lib_name.split(":", 1)
    board = pcbnew.LoadBoard(board_file)
    old = board.FindFootprintByReference(ref)
    if old is None:
        sys.exit("No footprint %s" % ref)
    new = load(lib, name)

    old_pads = {p.GetNumber(): p for p in old.Pads()}
    new_pads = {p.GetNumber(): p for p in new.Pads()}
    if set(old_pads) != set(new_pads):
        sys.exit("Pad numbers differ: %s has %s, %s has %s"
                 % (ref, sorted(old_pads), name, sorted(new_pads)))

    new.SetReference(old.GetReference())
    new.SetValue(old.GetValue())
    for field in SCHEMATIC_FIELDS:
        if old.HasField(field):
            new.SetField(field, old.GetFieldText(field))
    new.SetPath(old.GetPath())
    new.SetSheetname(old.GetSheetname())
    new.SetSheetfile(old.GetSheetfile())
    new.SetPosition(old.GetPosition())
    new.SetOrientation(old.GetOrientation())
    board.Add(new)
    for num, pad in new_pads.items():
        pad.SetNet(old_pads[num].GetNet())

    was = old.GetFPIDAsString()
    board.Remove(old)              # `old` stays referenced until exit (see phase1_setup.py)
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(board_file, board):
        sys.exit("SaveBoard failed")
    print("%s: %s -> %s, %d pads, nets kept. Saved %s" % (ref, was, lib_name, len(new_pads), board_file))
    sys.stdout.flush()
    os._exit(0)                    # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
