"""Phase 5: place the MCP4921 DAC block in the top-left corner, sync the copper text, and
give the block's GND pads their vias.

Run with KiCad's bundled Python from the project folder (KiCad must be closed):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/phase5_dac.py [radar_pcb.kicad_pcb]

Board coordinates in mm (board corner = 0, 0; KiCad page = board + (109, 72)).

What it does:
  - removes the old 2-pin J1 (VCO jumper header), which no longer has a schematic symbol; the
    VCO track from its pad to J2 pin 5 stays and now ends on C17 pad 1
  - places J1 (1x06 SPI header, Pmod order), U3 (MCP4921, SOIC-8), C18, R15 and C17
  - replaces every F.Cu text with phase2_place.TEXTS (J1 letters, legend lines, the name moved
    to the bottom-left block); run scripts/pin1_dots.py afterwards for U3's pin-1 dot
  - adds the "DAC GND fan-out" group: GND vias and short GND tracks for C18, C17 and U3
    pins 5/7, each via within 1 mm of its pads (as phase3_zones.py does for the rest of the board)

Floor plan (the signal routes are in scripts/trial_route_dac.py):
  J1 vertical on the left edge, pin 1 level with U3 pin 2 (CS), so pin 2 (DIN) is level with
  U3 pin 4 (SDI): both straight across. J1 pin 4 (SCK) runs under U3 and up the channel
  between its pad rows to pin 3's inner end, which removes the crossing between the Pmod
  order (CS, DIN, SCK) and the MCP4921's (CS, SCK, SDI).
  U3 pin 8 (VOUT) straight up to R15, R15 straight up to C17 pad 1 on the VCO track.
  3.3 V arrives on B.Cu from J2 pin 2 (under J2's pins, the only way past VCO, GND and I_IN),
  comes up at a via left of C18, then C18 pad 1 -> U3 pin 1 -> through the channel -> pin 6.

Safe to rerun: parts go to the same places, the text is rewritten and the fan-out group is
replaced.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase2_place import TEXTS, OX, OY, add_text, at, place_header, place_two_pad  # noqa: E402
import phase3_zones as p3  # noqa: E402

BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"
GROUP_NAME = "DAC GND fan-out"

U3_CENTRE = (11.225, 12.85)          # rot 0: pin 1 top left; pins n and 9 - n share a row
J1_PIN1 = (5.3, 12.215)              # level with U3 pin 2; pin n at y 12.215 + 2.54 (n - 1)
TWO_PAD = {                          # ref: (x, y, pad, direction that pad faces)
    "C17": (12.75, 5.55, "1", "right"),   # 100n, pad 1 = VCO on the old J1 pad's spot
    "R15": (13.70, 8.35, "1", "up"),      # 100R, pad 1 = VCO, pad 2 = U3 VOUT below
    "C18": (8.95, 9.0, "1", "left"),      # 100n, pad 1 = 3.3 V above U3 pin 1, pad 2 = GND
}

# GND vias (x, y) and the GND tracks to them: pad, then points ending at the via
FANOUT = [
    ((11.5, 9.0), [("C18", "2", [])]),
    ((10.1, 5.55), [("C17", "2", [])]),         # left of C17, 0.4 mm from its pad
    # right of U3: pins 7 and 5 meet at a via, round the outside of pin 6 (3.3 V); via within
    # 1 mm of both pads (check_layout.py)
    ((16.15, 13.485), [("U3", "7", [(14.88, 12.215)]), ("U3", "5", [(14.88, 14.755)])]),
]

# Where the pads must end up (board mm), checked after placing
EXPECT = {
    ("U3", "1"): (8.75, 10.945), ("U3", "4"): (8.75, 14.755),
    ("U3", "8"): (13.70, 10.945), ("U3", "5"): (13.70, 14.755),
    ("J1", "1"): (5.3, 12.215), ("J1", "2"): (5.3, 14.755), ("J1", "4"): (5.3, 19.835),
    ("J1", "6"): (5.3, 24.915),
    ("R15", "1"): (13.70, 7.4375), ("R15", "2"): (13.70, 9.2625),
    ("C17", "1"): (13.70, 5.55), ("C17", "2"): (11.80, 5.55),
    ("C18", "1"): (8.0, 9.0), ("C18", "2"): (9.9, 9.0),
}


def bxy(v):
    return pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY


def remove_old_j1(board):
    old = [f for f in board.GetFootprints()
           if f.GetReference() == "J1" and f.GetPath().AsString() == ""
           and f.GetFPID().GetLibItemName() == "PinHeader_1x02_P2.54mm_Vertical"]
    for f in old:
        board.Remove(f)
    return old                      # kept alive until exit (see phase1_setup.py)


def remove_previous_fanout(board):
    old = []
    for g in list(board.Groups()):
        if g.GetName() == GROUP_NAME:
            old.extend(list(g.GetItems()))
            old.append(g)
    for item in old:
        board.Remove(item)
    return old


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    keep = remove_old_j1(board)
    keep += remove_previous_fanout(board)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    if len([f for f in board.GetFootprints() if f.GetReference() == "J1"]) != 1:
        sys.exit("expected one J1 after removing the old 2-pin header")

    u3 = fps["U3"]
    u3.SetOrientationDegrees(0)
    u3.SetPosition(at(*U3_CENTRE))
    place_header(fps["J1"], "1", J1_PIN1, "down")
    for ref, (x, y, pad, direction) in TWO_PAD.items():
        place_two_pad(fps[ref], x, y, pad, direction)

    bad = []
    for (ref, num), want in EXPECT.items():
        got = bxy(fps[ref].FindPadByNumber(num).GetPosition())
        if max(abs(got[0] - want[0]), abs(got[1] - want[1])) > 0.005:
            bad.append("%s pad %s at (%.3f, %.3f), want (%.3f, %.3f)" % ((ref, num) + got + want))
    if bad:
        sys.exit("Placement check failed:\n  " + "\n  ".join(bad))

    texts = [d for d in board.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetLayer() == pcbnew.F_Cu]
    for t in texts:
        board.Remove(t)
    keep += texts
    for entry in TEXTS:
        add_text(board, *entry)

    gnd = board.FindNet("GND")
    group = pcbnew.PCB_GROUP(board)
    group.SetName(GROUP_NAME)
    board.Add(group)
    for (x, y), pads in FANOUT:
        via = p3.add_via(board, x, y, gnd)
        group.AddItem(via)
        for ref, num, bends in pads:
            pad = fps[ref].FindPadByNumber(num)
            if pad.GetNetname() != "GND":
                sys.exit("%s pad %s is %s, not GND" % (ref, num, pad.GetNetname()))
            pts = [pad.GetPosition()] + [at(*b) for b in bends] + [via.GetPosition()]
            for a, b in zip(pts, pts[1:]):
                group.AddItem(p3.add_track(board, a, b, p3.STUB_W, gnd))

    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")
    print("Removed the old 2-pin J1: %s" % ("yes" if any(f.GetClass() == "FOOTPRINT" for f in keep) else "not there"))
    print("Placed (KiCad page coordinates, part centre / pin 1):")
    for ref in ("J1", "U3", "C18", "R15", "C17"):
        f = fps[ref]
        p, p1 = f.GetPosition(), f.FindPadByNumber("1").GetPosition()
        print("  %-4s centre (%.2f, %.2f) rot %3.0f, pad 1 (%.2f, %.2f)"
              % (ref, pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), f.GetOrientationDegrees(),
                 pcbnew.ToMM(p1.x), pcbnew.ToMM(p1.y)))
    print("Text: %d replaced by %d; GND vias: %s" % (len(texts), len(TEXTS),
          ", ".join("(%.2f, %.2f)" % (OX + x, OY + y) for (x, y), _ in FANOUT)))
    print("Saved", BOARD_FILE)
    sys.stdout.flush()
    os._exit(0)                     # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
