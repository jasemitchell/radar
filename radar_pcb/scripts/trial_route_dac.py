"""The route plan for the DAC block (phase5_dac.py): print it, or lay it on a SCRATCH copy to
check it with DRC. Signal tracks on the real board are routed by hand.

Run with KiCad's bundled Python:

    .../python3 scripts/trial_route_dac.py --print              # the plan, KiCad page coordinates
    .../python3 scripts/trial_route_dac.py SCRATCH.kicad_pcb    # lay it on a copy, refill, save

Refuses to write to radar_pcb.kicad_pcb in the project folder.

Board coordinates (board corner = 0, 0). Points are track corners in order; first and last
points are pad centres or vias. All corners 45 or 90 degrees.
"""
import os
import sys

import pcbnew

MM = pcbnew.FromMM
OX, OY = 109.0, 72.0
SIG, PWR = 0.5, 0.8
VIA_DIA, VIA_DRILL = 1.6, 0.8

V33 = "/3.3 V"
# 3.3 V leaves the trunk (F.Cu, x 25.775 between C15 and U1) at T, crosses under the I input on
# B.Cu, and comes up at V just below U3. Taking it from J2 pin 2 instead would run B.Cu under
# J2 pin 4 (GND) and starve its thermal (pins 3 and 5 already block the sides).
T, V = (25.775, 12.6), (12.6, 16.6)
U3L, U3R = 8.75, 13.70   # U3 pad centres, left and right rows
ROW = [None, 10.945, 12.215, 13.485, 14.755]   # U3 rows: pin n (left) and 9 - n (right)
CH = 10.725              # SCK's column in the channel under U3 (pads' inner ends 9.725 / 12.725)
CH3 = 12.0               # 3.3 V's column in the channel

ROUTES = [
    (V33, "B.Cu", PWR, [T, (21.775, 16.6), V]),
    # up the channel to pin 6 (VREF)
    (V33, "F.Cu", SIG, [V, (CH3, 16.0), (CH3, ROW[3]), (U3R, ROW[3])]),
    # pin 1 (VDD) from that track, back up the channel above SCK
    (V33, "F.Cu", SIG, [(12.54, ROW[3]), (10.0, ROW[1]), (U3L, ROW[1])]),
    # C18 pad 1 (decoupling, above pin 1) to pin 1
    (V33, "F.Cu", SIG, [(8.0, 9.0), (8.0, 10.195), (U3L, ROW[1])]),
    # SPI, straight across from J1 (pin 1 level with U3 pin 2)
    ("Net-(J1-Pin_1)", "F.Cu", SIG, [(5.3, ROW[2]), (U3L, ROW[2])]),        # CS: J1.1 -> U3.2
    ("Net-(J1-Pin_2)", "F.Cu", SIG, [(5.3, ROW[4]), (U3L, ROW[4])]),        # DIN: J1.2 -> U3.4
    # SCK: J1.4 under U3, up the channel, into pin 3's inner end
    ("Net-(J1-Pin_4)", "F.Cu", SIG, [(5.3, 19.835), (8.725, 19.835), (CH, 17.835), (CH, ROW[3]), (U3L, ROW[3])]),
    # VOUT up to R15, R15 up to C17 / the VCO track
    ("Net-(U3-VoutA)", "F.Cu", SIG, [(U3R, ROW[1]), (U3R, 9.2625)]),
    ("/FPGA VoutA{slash}VCO", "F.Cu", SIG, [(U3R, 7.4375), (U3R, 5.55)]),
]
VIAS = [(V33, T), (V33, V)]


def page(p):
    return "(%.2f, %.2f)" % (OX + p[0], OY + p[1])


def print_plan():
    for net, layer, w, pts in ROUTES:
        print("%-22s %s %.1f mm: %s" % (net, layer, w, " -> ".join(page(p) for p in pts)))
    for net, p in VIAS:
        print("%-22s via %s" % (net, page(p)))


def lay(board_file):
    if os.path.abspath(board_file) == os.path.abspath("radar_pcb.kicad_pcb"):
        sys.exit("Trial routes go on a scratch copy only, not the project board")
    board = pcbnew.LoadBoard(board_file)
    at = lambda p: pcbnew.VECTOR2I(MM(OX + p[0]), MM(OY + p[1]))  # noqa: E731
    for net, layer, w, pts in ROUTES:
        if board.FindNet(net) is None:
            sys.exit("No net %s on the board" % net)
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
    print("Laid %d routes and %d vias on %s" % (len(ROUTES), len(VIAS), board_file))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print_plan() if sys.argv[1] == "--print" else lay(sys.argv[1])
    sys.stdout.flush()
    os._exit(0)                    # skip SWIG teardown (see phase1_setup.py)
