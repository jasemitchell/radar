"""Phase 6 (v3 layout): place every part, write the copper text and pin-1 dots, and add the GND
fan-out (GND vias and short GND tracks). Signal tracks are routed by hand: the plan is in
scripts/trial_route_v3.py.

Run with KiCad's bundled Python from the project folder (KiCad must be closed):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/phase6_v3_place.py [radar_pcb.kicad_pcb]

Board coordinates in mm (board corner = 0, 0; KiCad page = board + (109, 72)).

v3 follows the lab technician's advice (2026-12-08): no F.Cu tracks under any IC, 0.4 mm tracks,
0.5/1.3 mm vias, 0.3 mm text strokes, tracks leave connector pins at 90 degrees.

Floor plan:
  U1 (quad op-amp) in the middle; its centre line x = C is the I/Q mirror axis. I parts on the
  left, Q parts mirrored on the right. J2 (K-LC5) on the top edge, J4 (outputs) on the bottom
  edge, both with GND on x = C; I_IN / I_OUT on x = C - 2.54, Q on x = C + 2.54.
  Each channel: input from J2 down, left, down to C1 -> R2 -> -IN (pin 2); stage-1 out (pin 1)
  leaves up to a via and jumps on B.Cu past its own input to C3 (the one crossing the pinout
  forces); stage 2 on pins 5-7, out (pin 7) straight down to R13 / C14 / J4.
  Bias (+IN pins 3, 5, 10, 12): vias beside each pin, joined by a U on B.Cu under U1.
  DAC (U3, J1, C17, C18, R15) top left; LDO (U2, FB1, C11, C12) bottom left; the 3.3 V trunk
  runs down between them at x = 16.

Safe to rerun: parts go to the same places, copper text and dots are rewritten and the
"GND fan-out" group is replaced. Do not rerun after hand routing has started unless the
routes are meant to be redone.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase2_place import OX, OY, add_dot, add_text, at, place_header, place_two_pad  # noqa: E402

MM = pcbnew.FromMM
BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"
GROUP_NAME = "GND fan-out"

C = 27.54                       # U1 centre x = J2 GND pin = J4 GND pin
UY = 25.5                       # U1 centre y
R = [None] + [UY - 3.81 + 1.27 * i for i in range(7)]   # R[n]: y of pins n and 15 - n
PL = C - 3.45                   # outer end of U1's left pads
PX = C - 2.575                  # U1 left pad centres
VX = PL - 1.1                   # bias vias beside pins 3 and 5 (mirrored: 12 and 10)
VIA_DIA, VIA_DRILL = 1.3, 0.5
W = 0.4                         # every track

# I side two-pad parts: ref -> (x, y, pad, direction that pad faces). Q parts are mirrored.
I_PARTS = {
    "R1": (C - 1.83, 8.6, "1", "left"),      # I_IN load; GND pad toward the centre line
    "C1": (17.45, 15.2, "1", "up"),          # pad 1 I_IN on top
    "R2": (18.36, 18.0, "2", "right"),       # pad 2 = -INA on the right
    "R3": (22.26, 18.0, "2", "right"),       # feedback: pad 1 -INA left, pad 2 OUTA right
    "C2": (22.125, 20.0, "2", "right"),
    "C3": (17.95, 29.0, "1", "right"),       # pad 1 OUTA right, pad 2 left
    "R4": (17.91, 31.1, "2", "right"),       # pad 2 -INB right, pad 1 left
    "C4": (22.125, 32.0, "2", "right"),      # pad 1 -INB left, pad 2 OUTB right
    "R5": (22.26, 34.0, "2", "right"),
    "R13": (C - 2.56, 36.6, "1", "up"),      # OUTB in on top, I_OUT below
    "C14": (C - 3.335, 40.0, "1", "right"),  # I_OUT pad on the I_OUT column, GND left
}
Q_OF = {"R1": "R6", "C1": "C5", "R2": "R7", "R3": "R8", "C2": "C6", "C3": "C7", "R4": "R9",
        "C4": "C9", "R5": "R10", "R13": "R14", "C14": "C13"}
SHARED = {
    "C8": (20.0, 24.5, "1", "down"),         # U1 VDD: pad 1 on pin 4's row, GND above
    "R11": (17.19, 26.9, "2", "right"),      # 3.3 V (left, on the trunk) -> bias (right)
    "C16": (21.0, 9.075, "2", "up"),         # K-LC5 supply caps on the 3.3 V line from J2 pin 4
    "C15": (19.0, 9.075, "2", "up"),
    "C10": (36.0, 23.455, "1", "down"),      # bias cap: pad 1 on the pin-12 lane
    "R12": (38.56, 24.23, "1", "left"),      # bias -> GND
}
U3_CENTRE = (10.6, 12.9)        # rot 0: pins 1-4 left (top to bottom), 8-5 right
J1_PIN1 = (4.8, 10.995)         # J1 vertical; pin 2 (SCK) level with U3 pin 3
U2_CENTRE = (12.0, 41.5)        # rot 180: pins 1-3 right, 4-5 left
OTHER = {
    "R15": (13.075, 8.4, "1", "up"),         # VCO on top, U3 VOUT below
    "C17": (15.2, 6.05, "1", "down"),        # VCO decoupling: pad 1 on the VCO line, GND up
    "C18": (8.125, 8.3, "1", "down"),        # U3 VDD: pad 1 above pin 1, GND up
    "FB1": (18.5, 42.5, "2", "right"),       # +5V from J4 pin 1 on the right
    "C11": (15.6, 40.0, "2", "up"),          # LDO input cap
    "C12": (10.08, 44.2, "1", "right"),      # LDO output cap, pad 1 under U2 pin 5
}

# Copper text: one letter per connector pin, a legend top right, the name block bottom right
LY_TOP, LY_BOT, PITCH = 3.12, 46.9, 2.7
TEXTS = [
    ("V", C - 7.62, LY_TOP), ("+", C - 5.08, LY_TOP), ("I", C - 2.54, LY_TOP),
    ("G", C, LY_TOP), ("Q", C + 2.54, LY_TOP),                                         # J2
    ("5", C - 5.08, LY_BOT), ("I", C - 2.54, LY_BOT), ("G", C, LY_BOT), ("Q", C + 2.54, LY_BOT),  # J4
    ("C", 2.75, 10.995), ("K", 2.75, 13.535), ("D", 2.75, 16.075), ("G", 2.75, 21.155),  # J1
    ("DAC", 6.0, 4.3), ("K-LC5", 36.0, 5.55),
] + [(t, 43.6, 4.0 + i * PITCH) for i, t in enumerate(
    ["G=GND", "V=VCO", "+=3V3", "5=+5V", "C=CS", "D=DIN", "K=SCK"])] + [
    (t, 41.3, 33.4 + i * PITCH) for i, t in enumerate(
        ["ID 23118285", "3RD YEAR", "FMCW RADAR", "IF AMP V3", "JASON", "MITCHELL"])]
DOTS = [(22.8, 21.4), (13.9, 43.6), (6.5, 9.5)]      # U1, U2, U3 pin 1 (pin1_dots.py order)

# GND fan-out: vias, and tracks from GND pads to them (first point on the pad)
GND_VIAS = [
    (19.7, 21.9),                   # C8
    (36.0, 21.0), (39.47, 22.6),    # C10, R12
    (34.7, R[4]),                   # U1 pin 11, right of the Q stage-1 jump
    (21.0, 11.3), (19.0, 11.3),     # C16, C15
    (15.2, 3.5), (6.4, 7.35),       # C17, C18
    (14.75, 12.265), (13.075, 16.6),  # U3 pins 7, 5
    (15.05, 41.15), (7.6, 44.2),    # U2 pin 2 + C11, C12
    (21.5, 40.0), (2 * C - 21.5, 40.0),   # C14, C13
    (C, 10.4),                      # R1 + R6
]
GND_TRACKS = [
    [(20.0, 23.55), (20.0, 22.2), (19.7, 21.9)],
    [(2 * C - PX, R[4]), (34.7, R[4])],
    [(36.0, 22.68), (36.0, 21.0)],
    [(39.47, R[3]), (39.47, 22.6)],
    [(21.0, 9.85), (21.0, 11.3)], [(19.0, 9.85), (19.0, 11.3)],
    [(C - 0.92, 8.6), (C, 9.52), (C, 10.4)],
    [(C + 0.92, 8.6), (C, 9.52)],
    [(C - 4.11, 40.0), (21.5, 40.0)],
    [(C + 4.11, 40.0), (2 * C - 21.5, 40.0)],
    [(15.2, 5.1), (15.2, 3.5)],
    [(13.075, 12.265), (14.75, 12.265)],
    [(13.075, 14.81), (13.075, 16.6)],
    [(8.125, 7.35), (6.4, 7.35)],
    [(13.14, 41.5), (14.7, 41.5), (15.05, 41.15)],
    [(15.6, 40.78), (15.05, 41.15)],
    [(9.3, 44.2), (7.6, 44.2)],
]


def mirror(direction):
    return {"left": "right", "right": "left"}.get(direction, direction)


def add_via(board, net, x, y):
    v = pcbnew.PCB_VIA(board)
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetPosition(at(x, y))
    v.SetWidth(MM(VIA_DIA))
    v.SetDrill(MM(VIA_DRILL))
    v.SetNet(net)
    board.Add(v)
    return v


def add_track(board, net, layer, a, b, w=W):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(at(*a))
    t.SetEnd(at(*b))
    t.SetWidth(MM(w))
    t.SetLayer(layer)
    t.SetNet(net)
    board.Add(t)
    return t


def place_all(fps):
    fps["U1"].SetOrientationDegrees(0)
    fps["U1"].SetPosition(at(C, UY))
    place_header(fps["J2"], "2", (C, 5.55), "left")         # 1 Q, 2 GND, 3 I, 4 3V3, 5 VCO
    place_header(fps["J4"], "1", (C - 5.08, 44.5), "right")  # 1 +5V, 2 I_OUT, 3 GND, 4 Q_OUT
    for ref, (x, y, pad, d) in I_PARTS.items():
        place_two_pad(fps[ref], x, y, pad, d)
        place_two_pad(fps[Q_OF[ref]], 2 * C - x, y, pad, mirror(d))
    fps["U3"].SetOrientationDegrees(0)
    fps["U3"].SetPosition(at(*U3_CENTRE))
    place_header(fps["J1"], "1", J1_PIN1, "down")
    fps["U2"].SetOrientationDegrees(180)
    fps["U2"].SetPosition(at(*U2_CENTRE))
    for ref, (x, y, pad, d) in list(SHARED.items()) + list(OTHER.items()):
        place_two_pad(fps[ref], x, y, pad, d)


def gnd_pad_at(board, p):
    """True if a GND pad covers board point p."""
    v = at(*p)
    return any(pad.GetNetname() == "GND" and pad.HitTest(v)
               for f in board.GetFootprints() for pad in f.Pads())


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    keep = []                        # removed items stay referenced until exit (see phase1_setup.py)
    for g in list(board.Groups()):
        if g.GetName() == GROUP_NAME:
            keep += list(g.GetItems()) + [g]
    keep += [d for d in board.GetDrawings() if d.GetLayer() == pcbnew.F_Cu]   # old text and dots
    for item in keep:
        board.Remove(item)

    place_all(fps)
    for entry in TEXTS:
        add_text(board, *entry)
    for x, y in DOTS:
        add_dot(board, x, y)

    bad = [pts[0] for pts in GND_TRACKS if not gnd_pad_at(board, pts[0])]
    if bad:
        sys.exit("GND track starts not on a GND pad: %s" % bad)
    gnd = board.FindNet("GND")
    group = pcbnew.PCB_GROUP(board)
    group.SetName(GROUP_NAME)
    board.Add(group)
    for x, y in GND_VIAS:
        group.AddItem(add_via(board, gnd, x, y))
    for pts in GND_TRACKS:
        for a, b in zip(pts, pts[1:]):
            group.AddItem(add_track(board, gnd, pcbnew.F_Cu, a, b))

    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")
    print("Placed %d footprints; %d texts, %d dots; GND fan-out: %d vias, %d tracks"
          % (len(fps), len(TEXTS), len(DOTS), len(GND_VIAS), sum(len(p) - 1 for p in GND_TRACKS)))
    print("Saved", BOARD_FILE)
    sys.stdout.flush()
    os._exit(0)                     # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
