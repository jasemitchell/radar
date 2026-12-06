"""The route plan for the tracks round U1 (SOIC-14): print it, or lay it on a SCRATCH copy to
check it with DRC. Signal tracks on the real board are routed by hand.

Run with KiCad's bundled Python:

    .../python3 scripts/trial_route.py --print              # the plan, KiCad page coordinates
    .../python3 scripts/trial_route.py SCRATCH.kicad_pcb    # lay it on a copy, refill, save

Refuses to write to radar_pcb.kicad_pcb in the project folder.

The plan is written in board coordinates (board corner = 0, 0) for the I side and the shared
nets; each I-side route is mirrored about x = 25 onto its Q net. Points are track corners,
in order. Each track starts and ends on a pad centre or a via, so the first and last points
are pad centres.
"""
import os
import sys

import pcbnew

MM = pcbnew.FromMM
OX, OY, CX = 109.0, 72.0, 25.0
SIG, PWR = 0.5, 0.8
VIA_DIA, VIA_DRILL = 1.6, 0.8

# U1 rows (pin n and pin 15 - n), and the x of the pads' centres
ROW = [None] + [19.86 + 1.27 * i for i in range(7)]
PL, PR = 22.425, 27.575
# Channel under U1: -INA / bias-left track, 3.3 V, -IND / bias-right track
CH_L, CH_C, CH_R = 24.0, 25.0, 26.0

# I side: (net, layer, width, [points]); mirrored onto Q_NET[net]
I_ROUTES = [
    # Stage 1 input: R2 pad 2 down, 45 degrees into the channel, down to pin 2's inner end
    ("/I_IN_first", "F.Cu", SIG, [(21.6, 13.5625), (21.6, 16.6), (CH_L, 19.0), (CH_L, ROW[2]), (PL, ROW[2])]),
    # ...and out of pin 2's outer end to the feedback pair (C2 pad 1, R3 pad 1)
    ("/I_IN_first", "F.Cu", SIG, [(PL, ROW[2]), (17.4, ROW[2])]),
    # OUTA: pin 1 to the feedback pair (C2 pad 2, R3 pad 2), on left and down to C3 pad 1
    ("Net-(C2-Pad2)", "F.Cu", SIG, [(PL, ROW[1]), (13.6, ROW[1]), (13.6, 22.45)]),
    # C3 pad 2 straight down to R4 pad 1
    ("Net-(C3-Pad2)", "F.Cu", SIG, [(13.6, 24.35), (13.6, ROW[6])]),
    # -INB: R4 pad 2 right along row 6 through R5 pad 1 and C4 pad 1 to pin 6
    ("/I_IN_second", "F.Cu", SIG, [(15.425, ROW[6]), (PL, ROW[6])]),
    # OUTB: pin 7 left along row 7 through C4 pad 2 to R5 pad 2; a branch down to R13 pad 1
    ("Net-(C4-Pad2)", "F.Cu", SIG, [(PL, ROW[7]), (21.19, ROW[7])]),
    ("Net-(C4-Pad2)", "F.Cu", SIG, [(21.19, ROW[7]), (17.4, ROW[7])]),
    ("Net-(C4-Pad2)", "F.Cu", SIG, [(21.19, ROW[7]), (21.19, 33.7375)]),
]
Q_NET = {"/I_IN_first": "/Q_IN_first", "Net-(C2-Pad2)": "Net-(C6-Pad2)",
         "Net-(C3-Pad2)": "Net-(C7-Pad2)", "/I_IN_second": "/Q_IN_second",
         "Net-(C4-Pad2)": "Net-(C9-Pad2)"}

BIAS = "Net-(U1A-+)"
V33 = "/3.3 V"
V3 = (CX, 29.6)          # 3.3 V via where the channel ends: the one hop, under the Q output
VU = (30.8, 31.0)        # ...and where it comes up again, on U2's side
SHARED_ROUTES = [
    # 3.3 V: J2 pin 2 -> C16 -> C15 (power width), then down the middle of the channel
    (V33, "F.Cu", PWR, [(CX, 5.55), (CX, 6.775), (25.775, 7.55), (25.775, 11.0)]),
    (V33, "F.Cu", SIG, [(25.775, 11.0), (25.775, 12.0), (CX, 12.775), (CX, ROW[4]), V3]),
    (V33, "F.Cu", SIG, [(CX, ROW[4]), (PL, ROW[4])]),                 # pin 4
    (V33, "F.Cu", SIG, [V3, (24.03, 30.57), (24.03, 31.6)]),          # C8 pad 1
    (V33, "F.Cu", SIG, [(23.97, 31.6), (23.97, 33.4875)]),            # C8 pad 1 to R11 pad 1
    (V33, "B.Cu", PWR, [V3, (29.4, 29.6), VU]),                        # the hop
    (V33, "F.Cu", PWR, [VU, (37.0, 31.0), (43.15, 37.15), (43.15, 40.625)]),  # C12 pad 1
    (V33, "F.Cu", PWR, [(43.15, 40.65), (41.3375, 40.65)]),            # U2 pin 5
    # Bias: pin 3 round the outside of pin 4 to pin 5
    (BIAS, "F.Cu", SIG, [(PL, ROW[3]), (20.85, ROW[3]), (20.85, ROW[5]), (PL, ROW[5])]),
    # pin 5 into the channel, down, round the U under U1 and back up to pin 12
    (BIAS, "F.Cu", SIG, [(PL, ROW[5]), (CH_L, ROW[5]), (CH_L, 28.3), (22.55, 29.75), (22.55, 35.3125),
                         (27.45, 35.3125), (27.45, 29.75), (CH_R, 28.3), (CH_R, ROW[3]), (PR, ROW[3])]),
    (BIAS, "F.Cu", SIG, [(CH_R, ROW[5]), (PR, ROW[5])]),               # pin 10
    (BIAS, "F.Cu", SIG, [(CX, 35.3125), (CX, 37.175)]),                # C10 pad 1
    (BIAS, "F.Cu", SIG, [(23.0, 35.3125), (23.0, 37.3375)]),           # R12 pad 1
]
VIAS = [(V33, V3), (V33, VU)]


def routes():
    out = list(SHARED_ROUTES)
    for net, layer, w, pts in I_ROUTES:
        out.append((net, layer, w, pts))
        out.append((Q_NET[net], layer, w, [(2 * CX - x, y) for x, y in pts]))
    return out


def page(p):
    return "(%.2f, %.2f)" % (OX + p[0], OY + p[1])


def print_plan():
    for net, layer, w, pts in routes():
        print("%-15s %s %.1f mm: %s" % (net, layer, w, " -> ".join(page(p) for p in pts)))
    for net, p in VIAS:
        print("%-15s via %s" % (net, page(p)))


def lay(board_file):
    if os.path.abspath(board_file) == os.path.abspath("radar_pcb.kicad_pcb"):
        sys.exit("Trial routes go on a scratch copy only, not the project board")
    board = pcbnew.LoadBoard(board_file)
    at = lambda p: pcbnew.VECTOR2I(MM(OX + p[0]), MM(OY + p[1]))
    for net, layer, w, pts in routes():
        for a, b in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(at(a))
            t.SetEnd(at(b))
            t.SetWidth(MM(w))
            t.SetLayer(board.GetLayerID(layer))
            t.SetNet(board.FindNet(net))
            board.Add(t)
    for net, p in VIAS:
        v = pcbnew.PCB_VIA(board)
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetPosition(at(p))
        v.SetWidth(MM(VIA_DIA))
        v.SetDrill(MM(VIA_DRILL))
        v.SetNet(board.FindNet(net))
        board.Add(v)
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(board_file, board):
        sys.exit("SaveBoard failed")
    print("Laid %d routes and %d vias on %s" % (len(routes()), len(VIAS), board_file))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print_plan() if sys.argv[1] == "--print" else lay(sys.argv[1])
    sys.stdout.flush()
    os._exit(0)                    # skip SWIG teardown (see phase1_setup.py)
