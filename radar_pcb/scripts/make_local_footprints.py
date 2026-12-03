"""Build the project footprint library radar_local.pretty with the lab's pad size.

The lab wants every through-hole pad (components, connectors, test pins) to be a
1.0 mm hole in a 1.8 mm pad. This copies the stock KiCad footprints we use, changes
only the through-hole pads (size, and square thermal spokes), and saves them in radar_local.pretty next to the project.
It also writes the project fp-lib-table entry (plain text: the API has no call for it).

Run with KiCad's bundled Python from the project folder:

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/make_local_footprints.py

Safe to rerun: it overwrites the footprints it makes and leaves anything else in the library.
"""
import os
import sys

import pcbnew

MM = pcbnew.FromMM

STOCK = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
LIB_NAME = "radar_local"
LIB_DIR = os.path.abspath(LIB_NAME + ".pretty")
PAD, DRILL = 1.8, 1.0

# (stock library, stock footprint, name in radar_local)
FOOTPRINTS = [
    ("Package_DIP", "DIP-14_W7.62mm", "DIP-14_W7.62mm"),
    ("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", "PinHeader_1x02_P2.54mm_Vertical"),
    ("Connector_PinHeader_2.54mm", "PinHeader_1x04_P2.54mm_Vertical", "PinHeader_1x04_P2.54mm_Vertical"),
    ("Connector_PinHeader_2.54mm", "PinHeader_1x05_P2.54mm_Vertical", "PinHeader_1x05_P2.54mm_Vertical"),
    # Renamed, because the stock name states a 2.0 mm pad
    ("TestPoint", "TestPoint_THTPad_D2.0mm_Drill1.0mm", "TestPoint_THTPad_D1.8mm_Drill1.0mm"),
]

FP_LIB_TABLE = """(fp_lib_table
  (version 7)
  (lib (name "%s")(type "KiCad")(uri "${KIPRJMOD}/%s.pretty")(options "")(descr "Stock footprints with lab pads: 1.0 mm hole in 1.8 mm pad"))
)
""" % (LIB_NAME, LIB_NAME)


def make(stock_lib, stock_name, new_name):
    fp = pcbnew.FootprintLoad(os.path.join(STOCK, stock_lib + ".pretty"), stock_name)
    if fp is None:
        sys.exit("Not found: %s:%s" % (stock_lib, stock_name))
    for pad in fp.Pads():
        if pad.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
            continue
        pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(MM(PAD), MM(PAD)))
        pad.SetDrillSize(pcbnew.VECTOR2I(MM(DRILL), MM(DRILL)))
        # Square thermal spokes: the default 45 degrees on round pads runs into the next
        # pin's 1 mm pour clearance at 2.54 mm pitch, leaving GND pins unconnected.
        pad.SetThermalSpokeAngleDegrees(90)
    fp.SetFPID(pcbnew.LIB_ID(LIB_NAME, new_name))
    fp.SetLibDescription(fp.GetLibDescription() + " (copy of %s:%s with %.1f mm hole in %.1f mm pad)"
                         % (stock_lib, stock_name, DRILL, PAD))
    kicad_io().FootprintSave(LIB_DIR, fp)
    return fp


def kicad_io():
    # pcbnew.FootprintSave() guesses the library format from the folder's contents, which
    # fails for a new, empty folder, so name the KiCad format explicitly.
    return pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)


def check(name):
    fp = kicad_io().FootprintLoad(LIB_DIR, name)
    bad = []
    for pad in fp.Pads():
        if pad.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
            continue
        s, d = pad.GetSize(pcbnew.F_Cu), pad.GetDrillSize()
        dims = tuple(round(pcbnew.ToMM(v), 3) for v in (s.x, s.y, d.x, d.y))
        if dims != (PAD, PAD, DRILL, DRILL):
            bad.append((pad.GetNumber(), dims))
    n = len(fp.Pads())
    print("  %s:%-38s %2d pads  %s" % (LIB_NAME, name, n, "OK" if not bad else "WRONG %s" % bad))
    return not bad


def main():
    # A .pretty library is just a folder. (pcbnew.FootprintLibCreate fails here for the
    # same reason as FootprintSave: see kicad_io().)
    os.makedirs(LIB_DIR, exist_ok=True)
    for stock_lib, stock_name, new_name in FOOTPRINTS:
        make(stock_lib, stock_name, new_name)
    print("Saved to %s:" % LIB_DIR)
    ok = all([check(new_name) for _, _, new_name in FOOTPRINTS])

    if os.path.exists("fp-lib-table") and LIB_NAME not in open("fp-lib-table").read():
        sys.exit("fp-lib-table exists without %s: add the entry by hand (Preferences > Manage Footprint Libraries)" % LIB_NAME)
    if not os.path.exists("fp-lib-table"):
        with open("fp-lib-table", "w") as f:
            f.write(FP_LIB_TABLE)
        print("Wrote fp-lib-table")
    sys.stdout.flush()
    os._exit(0 if ok else 1)          # skip SWIG teardown noise


if __name__ == "__main__":
    main()
