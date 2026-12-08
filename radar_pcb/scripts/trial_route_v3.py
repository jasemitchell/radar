"""The v3 route plan (placement: phase6_v3_place.py): print it in KiCad page coordinates, or lay
it on a SCRATCH copy to check it with DRC. Signal tracks on the real board are routed by hand.

    .../python3 scripts/trial_route_v3.py --print              # the plan, KiCad page coordinates
    .../python3 scripts/trial_route_v3.py SCRATCH.kicad_pcb    # lay it on a copy, refill, save

Refuses to write to radar_pcb.kicad_pcb in the project folder. Every track is 0.4 mm (the net
class width); vias 1.3 / 0.5 mm. Points are track corners in order, first and last on a pad
centre or via; corners are 45 or 90 degrees. The I side is given; the Q side is its mirror
image about x = C (NETQ maps the nets).
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase6_v3_place import C, PX, R, VX, OX, OY, W, add_track, add_via  # noqa: E402

OUTA, N2, N6, N7 = "Net-(C2-Pad2)", "/I_IN_first", "/I_IN_second", "Net-(C4-Pad2)"
BIAS, V33, VCO = "Net-(U1A-+)", "/3.3 V", "/FPGA VoutA{slash}VCO"
NETQ = {"/I_IN": "/Q_IN", "Net-(C1-Pad2)": "Net-(C5-Pad2)", N2: "/Q_IN_first", OUTA: "Net-(C6-Pad2)",
        "Net-(C3-Pad2)": "Net-(C7-Pad2)", N6: "/Q_IN_second", N7: "Net-(C9-Pad2)", "/I_OUT": "/Q_OUT"}

# (label, net, layer, points); mirrored to the Q side
M_TRACKS = [
    ("input: J2.3 -> C1", "/I_IN", "F.Cu", [(C - 2.54, 5.55), (C - 2.54, 10.5), (C - 5.04, 13.0), (17.45, 13.0), (17.45, 14.25)]),
    ("C1 -> R2", "Net-(C1-Pad2)", "F.Cu", [(17.45, 16.15), (17.45, 18.0)]),
    ("R2 -> R3 -> pin 2 (-INA)", N2, "F.Cu", [(19.27, 18.0), (21.35, 18.0), (21.35, 22.2), (22.11, R[2]), (PX, R[2])]),
    ("pin 1 (OUTA) -> via -> C2 / R3", OUTA, "F.Cu", [(24.7, R[1]), (24.7, 20.0), (22.9, 20.0), (22.9, 18.0), (23.17, 18.0)]),
    ("OUTA jump under -INA", OUTA, "B.Cu", [(24.7, 20.0), (21.7, 23.0), (21.7, 27.7), (20.4, 29.0)]),
    ("OUTA via -> C3", OUTA, "F.Cu", [(20.4, 29.0), (18.9, 29.0)]),
    ("C3 -> R4", "Net-(C3-Pad2)", "F.Cu", [(17.0, 29.0), (17.0, 31.1)]),
    ("pin 6 (-INB) -> R4, C4 / R5", N6, "F.Cu", [(PX, R[6]), (23.9, R[6]), (20.84, 31.1), (18.82, 31.1)]),
    ("-INB -> C4 / R5 left pads", N6, "F.Cu", [(21.35, 31.1), (21.35, 34.0)]),
    ("pin 7 (OUTB) -> C4 / R5 right pads", N7, "F.Cu", [(PX, R[7]), (24.98, 32.0), (22.9, 32.0), (22.9, 34.0), (23.17, 34.0)]),
    ("OUTB -> R13", N7, "F.Cu", [(24.98, 32.0), (24.98, 35.69)]),
    ("R13 -> C14 -> J4.2", "/I_OUT", "F.Cu", [(24.98, 37.51), (24.98, 44.5)]),
    ("pin 3 -> bias via", BIAS, "F.Cu", [(PX, R[3]), (VX, R[3])]),
    ("pin 5 -> bias via", BIAS, "F.Cu", [(PX, R[5]), (VX, R[5])]),
]
M_VIAS = [
    ("OUTA, above pin 1", OUTA, (24.7, 20.0)),
    ("OUTA, by C3", OUTA, (20.4, 29.0)),
    ("bias, pin 3", BIAS, (VX, R[3])),
    ("bias, pin 5", BIAS, (VX, R[5])),
]
TRACKS = [
    # U1 supply and bias
    ("bias U under U1 (pins 3/5 -> 12/10)", BIAS, "B.Cu", [(VX, R[3]), (VX, R[5]), (2 * C - VX, R[5]), (2 * C - VX, R[3])]),
    ("bias via (pin 5) -> R11", BIAS, "F.Cu", [(VX, R[5]), (22.86, 26.9), (18.1, 26.9)]),
    ("pin 12 -> C10 -> R12", BIAS, "F.Cu", [(2 * C - VX, R[3]), (37.65, R[3])]),
    ("pin 4 (VDD) -> C8", V33, "F.Cu", [(PX, R[4]), (20.0, R[4])]),
    # 3.3 V: J2.4 -> C16, C15 -> trunk down x = 16 -> C8 / R11, U3, LDO
    ("J2.4 -> C16, C15", V33, "F.Cu", [(C - 5.08, 5.55), (C - 5.08, 8.3), (19.0, 8.3)]),
    ("trunk", V33, "F.Cu", [(19.0, 8.3), (16.0, 8.3), (16.0, 24.0)]),
    ("trunk -> C8", V33, "F.Cu", [(16.0, 24.0), (16.0, 25.45), (20.0, 25.45)]),
    ("R11", V33, "F.Cu", [(16.28, 26.9), (16.28, 25.45)]),
    ("trunk -> U2 pin 5 (LDO out) -> C12", V33, "F.Cu", [(16.0, 24.0), (12.5, 24.0), (9.5, 27.0), (9.5, 41.09), (10.86, 42.45), (10.86, 44.2)]),
    ("trunk -> U3 pin 6 (VREF)", V33, "F.Cu", [(13.075, 13.535), (16.0, 13.535)]),
    ("U3 pin 1 (VDD) -> C18 -> via", V33, "F.Cu", [(8.125, 11.0), (8.125, 9.25), (9.6, 9.25)]),
    ("U3 VDD jump under R15", V33, "B.Cu", [(9.6, 9.25), (16.0, 9.25)]),
    # DAC
    ("J2.5 (VCO) -> C17 -> R15", VCO, "F.Cu", [(C - 7.62, 5.55), (C - 7.62, 7.0), (13.075, 7.0), (13.075, 7.49)]),
    ("R15 -> U3 pin 8 (VOUT)", "Net-(U3-VoutA)", "F.Cu", [(13.075, 9.31), (13.075, 11.0)]),
    ("J1.1 (CS) -> U3 pin 2", "Net-(J1-Pin_1)", "F.Cu", [(4.8, 11.0), (5.8, 11.0), (7.065, 12.265), (8.125, 12.265)]),
    ("J1.2 (SCK) -> U3 pin 3", "Net-(J1-Pin_2)", "F.Cu", [(4.8, 13.535), (8.125, 13.535)]),
    ("J1.3 (DIN) -> U3 pin 4", "Net-(J1-Pin_3)", "F.Cu", [(4.8, 16.075), (5.8, 16.075), (7.07, 14.805), (8.125, 14.805)]),
    # LDO
    ("J4.1 (+5V) -> FB1", "+5V", "F.Cu", [(C - 5.08, 44.5), (C - 5.08, 42.5), (19.29, 42.5)]),
    ("FB1 -> C11 -> U2 pin 1 (EN)", "Net-(U2-EN)", "F.Cu", [(13.14, 42.45), (17.71, 42.45), (17.71, 39.22), (15.6, 39.22)]),
    ("U2 pin 3 (VIN) -> C11", "Net-(U2-EN)", "F.Cu", [(13.14, 40.55), (13.8, 40.55), (15.13, 39.22)]),
]
VIAS = [("U3 VDD, by C18", V33, (9.6, 9.25)), ("U3 VDD, on the trunk", V33, (16.0, 9.25))]


def mirrored():
    m = lambda pts: [(2 * C - x, y) for x, y in pts]  # noqa: E731
    tracks = ([(lbl, n, l, p) for lbl, n, l, p in M_TRACKS]
              + [("Q: " + lbl, NETQ.get(n, n), l, m(p)) for lbl, n, l, p in M_TRACKS] + TRACKS)
    vias = M_VIAS + [("Q: " + lbl, NETQ.get(n, n), m([p])[0]) for lbl, n, p in M_VIAS] + VIAS
    return tracks, vias


def page(p):
    return "(%.2f, %.2f)" % (OX + p[0], OY + p[1])


def print_plan():
    tracks, vias = mirrored()
    print("All tracks %.1f mm. KiCad page coordinates (board corner = 109, 72).\n" % W)
    print("Vias (1.3 / 0.5 mm):")
    for lbl, net, p in vias:
        print("  %-32s %-16s %s" % (lbl, net, page(p)))
    print("\nTracks:")
    for lbl, net, layer, pts in tracks:
        print("  %-38s %-16s %s  %s" % (lbl, net, layer, " -> ".join(page(p) for p in pts)))


def lay(board_file):
    if os.path.abspath(board_file) == os.path.abspath("radar_pcb.kicad_pcb"):
        sys.exit("Trial routes go on a scratch copy only, not the project board")
    board = pcbnew.LoadBoard(board_file)
    tracks, vias = mirrored()
    for _, net, _ in vias:
        if board.FindNet(net) is None:
            sys.exit("No net %s on the board" % net)
    for _, net, (x, y) in vias:
        add_via(board, board.FindNet(net), x, y)
    for _, net, layer, pts in tracks:
        if board.FindNet(net) is None:
            sys.exit("No net %s on the board" % net)
        for a, b in zip(pts, pts[1:]):
            add_track(board, board.FindNet(net), board.GetLayerID(layer), a, b)
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(board_file, board):
        sys.exit("SaveBoard failed")
    print("Laid %d routes and %d vias on %s" % (len(tracks), len(vias), board_file))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print_plan() if sys.argv[1] == "--print" else lay(sys.argv[1])
    sys.stdout.flush()
    os._exit(0)                    # skip SWIG teardown (see phase1_setup.py)
