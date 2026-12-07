"""Phase 2: place every footprint, add copper text and pin-1 dots.

Run with KiCad's bundled Python from the project folder (KiCad must be closed):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/phase2_place.py [radar_pcb.kicad_pcb]

Coordinates below are board coordinates in mm: (0, 0) is the board's top-left corner,
x to the right, y down, board 50 x 50. The I channel and shared parts are listed; each
Q part is placed as the exact mirror image of its I partner about x = 25 (U1's centre line).
Safe to rerun: it replaces the copper text and dots it made before.

Floor plan (see the Phase 2 notes in the commit message for the routing plan):
  top edge    J1 (VCO ramp) | J2 (K-LC5), pin 2 (VCC) on the centre line
  centre      U1 (SOIC-14), pin 1 top left; I parts left, Q parts mirrored right
  below U1    bias network and U1 decoupling on the centre line, output resistors under
              pins 7 and 8

Channel under U1 (between the pad rows, 3.4 mm with radar_local's SOIC pads): -INA, 3.3 V
and -IND come down from the top; the 3.3 V reaches pin 4 and carries on down to the
bottom, flanked lower down by the bias tracks from pins 5 and 10/12. Pin 3 joins pin 5
round the outside of pin 4. Below U1 the two bias tracks join round a U that holds C8,
R11 and the 3.3 V via to U2.
  bottom edge J4 (PYNQ) with I_OUT/Q_OUT either side of the centre line; LDO block bottom right
"""
import os
import sys

import pcbnew

MM = pcbnew.FromMM
BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"

OX, OY = 109.0, 72.0     # board top-left corner in KiCad page coordinates
CENTRE_X = 25.0          # U1's vertical centre line, the I/Q mirror axis

# U1: pin 1 position. The SOIC's pad rows are 5.15 mm apart (pad centres), so U1 is centred
# on x = 25; its centre stays at y = 23.67, where the DIP's was. Rows: pin n at y 19.86 + 1.27(n-1).
U1_CENTRE_Y = 23.67
U1_PIN1 = (CENTRE_X - 2.575, U1_CENTRE_Y - 3 * 1.27)
ROW = [None] + [U1_PIN1[1] + 1.27 * i for i in range(7)]     # ROW[n]: y of pins n and 15 - n

# Headers: (ref, anchor pad, anchor position, direction in which pad numbers increase)
HEADERS = [
    # J1 (now the DAC's 1x06 SPI header) is placed by phase5_dac.py
    ("J2", "2", (CENTRE_X, 5.55), "left"),  # 1 Q, 2 VCC, 3 I, 4 GND, 5 VCO: I/Q symmetric about VCC
    ("J4", "4", (CENTRE_X - 1.27, 44.5), "left"),  # 4 I_OUT, 3 Q_OUT either side of centre; 2 GND, 1 +5V
]

# Two-pad parts: ref -> (x, y, pad, direction that pad faces from the part centre)
I_SIDE = {
    # Input: J2 pin 3 -> C1 -> R2 in a column above U1's left row; R1 loads I_IN to GND.
    "R1": (19.5, 9.6, "1", "up"),      # 1k, pad 1 = I_IN
    "C1": (21.6, 9.15, "1", "up"),    # 100n, pad 1 = I_IN
    "R2": (21.6, 12.65, "2", "down"),   # 2.2k, pad 2 = -INA (track runs down the channel under U1 to pin 2)
    # Stage 1 feedback, bridging pins 1 (OUTA) and 2 (-INA) on the outside of the row: one
    # pad level with each pin, so both tracks run straight out from the pins
    "C2": (19.5, (ROW[1] + ROW[2]) / 2, "2", "up"),   # 33p, pad 2 = OUTA, pad 1 = -INA
    "R3": (17.4, (ROW[1] + ROW[2]) / 2, "2", "up"),   # 100k, pad 2 = OUTA, pad 1 = -INA
    # Stage 2 input: OUTA runs left past R3, down to C3, then R4 brings it in level with pin 6
    "C3": (13.6, 23.4, "1", "up"),       # 3.3n, pad 1 = OUTA (long track = low impedance)
    "R4": (14.5125, ROW[6], "2", "right"),  # 100k, pad 2 = -INB; pad 1 straight below C3 pad 2
    # Stage 2 feedback, bridging pins 6 (-INB) and 7 (OUTB), like stage 1
    "C4": (19.5, (ROW[6] + ROW[7]) / 2, "1", "up"),   # 33p, pad 1 = -INB
    "R5": (17.4, (ROW[6] + ROW[7]) / 2, "1", "up"),   # 100k, pad 1 = -INB
    # Output: pin 7 -> R13 -> J4 pin 4, C14 to GND near J4
    "R13": (21.19, 34.65, "1", "up"),   # 100R, pad 1 = OUTB
    "C14": (21.19, 39.85, "1", "up"),   # 1n, pad 1 = I_OUT
}
# I part -> Q part (Q stage 1 = amp D, pins 12-14; Q stage 2 = amp C, pins 8-10)
MIRROR = {"R1": "R6", "C1": "C5", "R2": "R7", "C2": "C6", "R3": "R8", "C3": "C7",
          "R4": "R9", "C4": "C9", "R5": "R10", "R13": "R14", "C14": "C13"}

SHARED = {
    # K-LC5 supply, straight below J2 pin 2 (VCC); VCC pads on the right, GND pads on the left
    "C16": (CENTRE_X, 8.25, "1", "right"),   # 100n, nearest J2
    "C15": (CENTRE_X, 11.0, "1", "right"),  # 10u
    # U1 decoupling, just below U1 where the 3.3 V leaves the channel (pin 4's outside end
    # is boxed in by the pin 3-5 bias loop); its GND via sits below pad 2
    "C8": (24.98, 31.6, "1", "left"),        # 100n, pad 1 = 3.3 V
    # Bias divider below U1: R11 pad 2 sits on the bias track that closes the U; C10 and
    # R12 hang below it
    "R11": (23.97, 34.4, "1", "up"),         # 560k, pad 1 = 3.3 V, below C8 pad 1
    # (inside the U, 4.4 mm wide, R11 and C8's GND via sit side by side with 0.47 mm gaps)
    "C10": (CENTRE_X, 37.95, "1", "up"),     # 1u, pad 1 = bias
    "R12": (23.0, 38.25, "1", "up"),         # 560k, pad 1 = bias
    # Power block, bottom right: J4 pin 1 (+5V) -> FB1 -> C11/U2 -> C12
    "FB1": (34.8, 44.5, "2", "left"),       # pad 2 = +5V
    "C11": (37.25, 43.4, "2", "up"),        # 1u, pad 2 = VIN, within 2 mm of U2 pin 3
    "C12": (43.15, 41.4, "1", "up"),        # 1u, pad 1 = 3.3 V, within 2 mm of U2 pin 5
}
U2_CENTRE = (40.2, 41.6)                    # pin 1 top left

# Copper text on F.Cu: (text, x, y). Text is etched like tracks, so the lab rules
# apply: strokes at least 0.4 mm (minimum track width), and letters big enough that the
# gaps inside them are about 0.4 mm too (minimum separation). Capitals only: lowercase
# loops are too small to etch at these sizes. DRC enforces this: rule "copper text" in
# radar_pcb.kicad_dru.
TEXT_T = 0.4
# KiCad caps the stroke at 25% of the smaller of height and width, so a 0.4 mm stroke
# needs letters at least 1.6 x 1.6 mm. Everything uses that one size.
TEXT_H = TEXT_W = 1.6
# Capitals reach 1.08 mm above centre and 0.92 below (Q's tail 1.07). Pin letters sit in the
# band between the 2 mm edge keep-out and the header pads (+0.4 mm): J1/J2 at y 5.55, J4 at y 44.5.
LABEL_Y_TOP, LABEL_Y_BOTTOM = 3.12, 46.9
PITCH = 2.7                                  # line spacing: 0.7 mm between lines
TEXTS = [
    # one letter per connector pin; the legend explains them
    ("V", 17.38, LABEL_Y_TOP), ("G", 19.92, LABEL_Y_TOP), ("I", 22.46, LABEL_Y_TOP),
    ("+", 25.00, LABEL_Y_TOP), ("Q", 27.54, LABEL_Y_TOP),                     # J2
    ("I", 23.73, LABEL_Y_BOTTOM), ("Q", 26.27, LABEL_Y_BOTTOM),
    ("G", 28.81, LABEL_Y_BOTTOM), ("5", 31.35, LABEL_Y_BOTTOM),               # J4
    # J1 (DAC SPI, vertical on the left edge, see phase5_dac.py): letters between the edge
    # keep-out and the pads; pins 3 and 6 are not connected
    ("C", 3.0, 12.215), ("D", 3.0, 14.755), ("K", 3.0, 19.835), ("G", 3.0, 22.375),
    ("DAC", 6.0, 4.3), ("K-LC5", 36.0, 5.55),
    # legend, right column (clear of the Q stage-1 output track at x ~36)
    ("G=GND", 42.5, 9.0), ("V=VCO", 42.5, 9.0 + PITCH),
    ("+=3V3", 42.5, 9.0 + 2 * PITCH), ("5=+5V", 42.5, 9.0 + 3 * PITCH),
    ("C=CS", 42.5, 9.0 + 4 * PITCH), ("D=DIN", 42.5, 9.0 + 5 * PITCH), ("K=SCK", 42.5, 9.0 + 6 * PITCH),
    # bottom left, below the I stage-2 parts, name last (the DAC took the top-left corner
    # where the name was)
] + [(line, 10.95, 32.95 + i * PITCH) for i, line in enumerate(
    ["ID 23118285", "3RD YEAR", "FMCW RADAR", "IF AMP V2", "JASON", "MITCHELL"])]
DOT_R = 0.4
# Pin-1 markers for U1, U2 and U3 (U3's sits above-left of pin 1, between J1 and C18). U1's sits above-left of pin 1, between the OUTA track and the
# -INA track coming down from R2.
DOTS = [(21.0, 18.7), (40.2, 39.5), (6.6, 10.4)]


def at(x, y):
    return pcbnew.VECTOR2I(MM(OX + x), MM(OY + y))


def pad_offset(fp, num):
    p, o = fp.FindPadByNumber(num).GetPosition(), fp.GetPosition()
    return pcbnew.ToMM(p.x - o.x), pcbnew.ToMM(p.y - o.y)


def faces(dx, dy, direction):
    return {"up": dy < -0.1 and abs(dx) < 0.1, "down": dy > 0.1 and abs(dx) < 0.1,
            "left": dx < -0.1 and abs(dy) < 0.1, "right": dx > 0.1 and abs(dy) < 0.1}[direction]


def orient(fp, pad, direction):
    """Rotate fp so that `pad` lies in `direction` from the footprint origin."""
    for rot in (0, 90, 180, 270):
        fp.SetOrientationDegrees(rot)
        if faces(*pad_offset(fp, pad), direction):
            return rot
    sys.exit("%s: no rotation puts pad %s %s" % (fp.GetReference(), pad, direction))


def place_two_pad(fp, x, y, pad, direction):
    orient(fp, pad, direction)
    fp.SetPosition(at(x, y))


def place_header(fp, anchor, pos, direction):
    other = str(int(anchor) + 1) if fp.FindPadByNumber(str(int(anchor) + 1)) else str(int(anchor) - 1)
    want = direction if int(other) > int(anchor) else {"left": "right", "right": "left"}[direction]
    for rot in (0, 90, 180, 270):
        fp.SetOrientationDegrees(rot)
        ax, ay = pad_offset(fp, anchor)
        bx, by = pad_offset(fp, other)
        if faces(bx - ax, by - ay, want):
            break
    ax, ay = pad_offset(fp, anchor)
    fp.SetPosition(at(pos[0] - ax, pos[1] - ay))


def clear_old_graphics(board):
    """Remove copper text and dots from an earlier run (keeps the Edge.Cuts outline)."""
    old = [d for d in board.GetDrawings() if d.GetLayer() == pcbnew.F_Cu]
    for d in old:
        board.Remove(d)
    return old                      # caller keeps these alive (see phase1_setup.py)


def add_text(board, text, x, y, h=TEXT_H, w=TEXT_W):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetLayer(pcbnew.F_Cu)
    t.SetPosition(at(x, y))
    t.SetTextSize(pcbnew.VECTOR2I(MM(w), MM(h)))
    t.SetTextThickness(MM(TEXT_T))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
    t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    board.Add(t)


def add_dot(board, x, y):
    c = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_CIRCLE)
    c.SetLayer(pcbnew.F_Cu)
    c.SetCenter(at(x, y))
    c.SetEnd(at(x + DOT_R, y))
    c.SetFilled(True)
    c.SetWidth(0)
    board.Add(c)


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    fps = {f.GetReference(): f for f in board.GetFootprints()}

    u1 = fps["U1"]
    u1.SetOrientationDegrees(0)
    ox, oy = pad_offset(u1, "1")
    u1.SetPosition(at(U1_PIN1[0] - ox, U1_PIN1[1] - oy))
    if not pad_offset(u1, "14")[0] > pad_offset(u1, "1")[0]:
        sys.exit("U1: pin 14 is not to the right of pin 1")

    fps["U2"].SetOrientationDegrees(0)
    fps["U2"].SetPosition(at(*U2_CENTRE))

    for ref, anchor, pos, direction in HEADERS:
        place_header(fps[ref], anchor, pos, direction)

    for ref, (x, y, pad, direction) in list(I_SIDE.items()) + list(SHARED.items()):
        place_two_pad(fps[ref], x, y, pad, direction)

    mirror_dir = {"left": "right", "right": "left", "up": "up", "down": "down"}
    for i_ref, q_ref in MIRROR.items():
        x, y, pad, direction = I_SIDE[i_ref]
        place_two_pad(fps[q_ref], 2 * CENTRE_X - x, y, pad, mirror_dir[direction])

    placed = set(I_SIDE) | set(MIRROR.values()) | set(SHARED) | {"U1", "U2"} | {h[0] for h in HEADERS}
    missing = sorted(set(fps) - placed)
    if missing:
        sys.exit("Not placed: %s" % ", ".join(missing))

    old = clear_old_graphics(board)
    for entry in TEXTS:
        add_text(board, *entry)
    for x, y in DOTS:
        add_dot(board, x, y)

    board.BuildConnectivity()
    if not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")
    print("Placed %d footprints, %d texts, %d dots; removed %d old graphics. Saved %s"
          % (len(fps), len(TEXTS), len(DOTS), len(old), BOARD_FILE))
    sys.stdout.flush()
    os._exit(0)          # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
