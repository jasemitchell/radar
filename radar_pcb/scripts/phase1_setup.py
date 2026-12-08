"""Phase 1: clear the old layout, draw a 50 x 50 mm outline, set design rules and net classes.

Run with KiCad's bundled Python (KiCad must not have the board open):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/phase1_setup.py [radar_pcb.kicad_pcb] [--rules-only]

Keeps every footprint and its nets; moves all footprints off the board to the right.
--rules-only sets the rules, net classes and custom rules and touches nothing else.
Net-class rules are stored in the .kicad_pro next to the board, which SaveBoard also writes.
Also writes <board>.kicad_dru with the custom rules (the API cannot set custom rules).
Safe to rerun.
"""
import os
import re
import sys

import pcbnew

MM = pcbnew.FromMM

RULES_ONLY = "--rules-only" in sys.argv
_args = [a for a in sys.argv[1:] if a != "--rules-only"]
BOARD_FILE = _args[0] if _args else "radar_pcb.kicad_pcb"

# Board outline: top-left corner and size (mm). Same place as the old outline.
ORIGIN_X, ORIGIN_Y = 109.0, 72.0
SIZE = 50.0
EDGE_WIDTH = 0.1

# Rules (mm). The lab PCB technician (2026-12-08) allows 0.4 mm tracks, 0.5 mm via holes in
# 1.3 mm pads and 0.3 mm copper text strokes; the ELEC0008 sheet's 0.8/1.6 mm vias are not needed.
MIN_CLEARANCE = 0.3
MIN_TRACK = 0.4
EDGE_CLEARANCE = 2.0
VIA_DIA, VIA_DRILL = 1.3, 0.5
TRACK_WIDTHS = [0.4, 0.5, 0.8]           # quick-pick widths in the track-width menu

NETCLASSES = {
    # name: (track width, clearance). Everything 0.4 mm: the board draws well under 100 mA (the
    # technician: 3.3 V does not need 0.8 mm), and at 0.5 mm the tracks on U1's neighbouring
    # 1.27 mm pin rows leave no room for the bias vias. Power is kept for its net patterns.
    "Default": (0.4, 0.4),
    "Power": (0.4, 0.4),
}
# Net-name patterns for the Power class. "/3.3 V" is today's label; "+3V3" covers a rename.
POWER_PATTERNS = ["+5V", "GND", "/3.3 V", "+3V3"]

# Custom DRC rules. (U2 used to need a 0.3 mm exception between its own pads; its
# radar_local footprint now has 0.55 mm pads, 0.4 mm apart: see make_local_footprints.py.)
CUSTOM_RULES = """(version 1)

# Copper text is etched like tracks: 0.3 mm strokes (the technician's minimum for text), and
# KiCad caps the stroke at a quarter of the letter size, so 1.2 mm letters (see phase2_place.py).
(rule "copper text"
    (layer outer)
    (condition "A.Type == 'Text'")
    (constraint text_thickness (min 0.3mm))
    (constraint text_height (min 1.2mm)))

# Through-hole GND pins (U1 pin 11, J1-J4 GND) join the plane on B.Cu. The F.Cu pour cannot
# reach them with two spokes between neighbouring pins, so it keeps clear of them instead.
(rule "THT pads: B.Cu plane only"
    (layer "F.Cu")
    (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
    (constraint zone_connection none))
"""

# Through-hole pad standard to report against (mm)
PTH_DRILL, PTH_PAD = 1.0, 1.8


def natural_key(ref):
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def clear_layout(board):
    # Collect everything before removing anything. In KiCad 10's SWIG bindings, once Python
    # garbage-collects a removed item the bindings lose their type information, so the
    # caller must keep the returned lists alive until the board has been saved.
    doomed = {
        "tracks": [t for t in board.GetTracks() if t.GetClass() != "PCB_VIA"],
        "vias": [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"],
        "zones": list(board.Zones()),
        "graphics": list(board.GetDrawings()),
        "groups": list(board.Groups()),
    }
    for items in doomed.values():
        for item in items:
            board.Remove(item)
    return doomed


def draw_outline(board):
    rect = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
    rect.SetLayer(pcbnew.Edge_Cuts)
    rect.SetStart(pcbnew.VECTOR2I(MM(ORIGIN_X), MM(ORIGIN_Y)))
    rect.SetEnd(pcbnew.VECTOR2I(MM(ORIGIN_X + SIZE), MM(ORIGIN_Y + SIZE)))
    rect.SetWidth(MM(EDGE_WIDTH))
    board.Add(rect)
    # Put the grid and drill/place origins on the board's top-left corner, so coordinates read 0..50 mm.
    ds = board.GetDesignSettings()
    origin = pcbnew.VECTOR2I(MM(ORIGIN_X), MM(ORIGIN_Y))
    ds.SetAuxOrigin(origin)
    ds.SetGridOrigin(origin)


def park_footprints(board):
    """Lay footprints out in rows below the board, sorted by reference."""
    x0 = ORIGIN_X
    max_row_width = SIZE
    gap = 2.0
    x, y, row_h = x0, ORIGIN_Y + SIZE + 8.0, 0.0
    for fp in sorted(board.GetFootprints(), key=lambda f: natural_key(f.GetReference())):
        fp.SetOrientationDegrees(0)
        bb = fp.GetBoundingBox(False)          # without text
        w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
        if x > x0 and x + w > x0 + max_row_width:
            x, y, row_h = x0, y + row_h + gap, 0.0
        # Offset from the footprint anchor to its bounding-box top-left corner
        pos = fp.GetPosition()
        dx = pcbnew.ToMM(pos.x - bb.GetX())
        dy = pcbnew.ToMM(pos.y - bb.GetY())
        fp.SetPosition(pcbnew.VECTOR2I(MM(x + dx), MM(y + dy)))
        x += w + gap
        row_h = max(row_h, h)


def set_rules(board):
    ds = board.GetDesignSettings()
    ds.m_MinClearance = MM(MIN_CLEARANCE)
    ds.m_TrackMinWidth = MM(MIN_TRACK)
    ds.m_CopperEdgeClearance = MM(EDGE_CLEARANCE)
    ds.m_ViasMinSize = MM(VIA_DIA)
    ds.m_ViasMinAnnularWidth = MM((VIA_DIA - VIA_DRILL) / 2)
    ds.m_MinThroughDrill = MM(VIA_DRILL)

    ds.m_TrackWidthList.clear()
    ds.m_TrackWidthList.append(0)              # entry 0 = "use net class width"
    for w in TRACK_WIDTHS:
        ds.m_TrackWidthList.append(MM(w))
    ds.m_ViasDimensionsList.clear()
    ds.m_ViasDimensionsList.append(pcbnew.VIA_DIMENSION(0, 0))
    ds.m_ViasDimensionsList.append(pcbnew.VIA_DIMENSION(MM(VIA_DIA), MM(VIA_DRILL)))

    ns = ds.m_NetSettings
    for name, (track, clear) in NETCLASSES.items():
        if name == "Default":
            nc = ns.GetDefaultNetclass()
        elif ns.HasNetclass(name):
            nc = ns.GetNetClassByName(name)
        else:
            nc = pcbnew.NETCLASS(name)
            ns.SetNetclass(name, nc)
        nc.SetTrackWidth(MM(track))
        nc.SetClearance(MM(clear))
        nc.SetViaDiameter(MM(VIA_DIA))
        nc.SetViaDrill(MM(VIA_DRILL))
    ns.ClearNetclassPatternAssignments()
    for pat in POWER_PATTERNS:
        ns.SetNetclassPatternAssignment(pat, "Power")
    ns.ClearAllCaches()
    board.SynchronizeNetsAndNetClasses(True)


def write_custom_rules():
    path = os.path.splitext(BOARD_FILE)[0] + ".kicad_dru"
    with open(path, "w") as f:
        f.write(CUSTOM_RULES)
    print("Wrote", path)


def report(board):
    ds = board.GetDesignSettings()
    print("Rules: min clearance %.2f, min track %.2f, edge %.2f, via min %.2f/%.2f, min annular %.2f"
          % tuple(pcbnew.ToMM(v) for v in (ds.m_MinClearance, ds.m_TrackMinWidth, ds.m_CopperEdgeClearance,
                                           ds.m_ViasMinSize, ds.m_MinThroughDrill, ds.m_ViasMinAnnularWidth)))
    ns = ds.m_NetSettings
    classes = [("Default", ns.GetDefaultNetclass())] + [(n, c) for n, c in ns.GetNetclasses().items()]
    for name, nc in classes:
        print("Net class %-8s track %.2f clearance %.2f via %.2f/%.2f"
              % (name, pcbnew.ToMM(nc.GetTrackWidth()), pcbnew.ToMM(nc.GetClearance()),
                 pcbnew.ToMM(nc.GetViaDiameter()), pcbnew.ToMM(nc.GetViaDrill())))
    print("Net -> class:")
    for name, net in sorted(board.GetNetsByName().items(), key=lambda kv: str(kv[0])):
        if str(name):
            print("   %-28s %s" % (name, net.GetNetClassName()))

    print("Through-hole pads (want %.1f mm drill in %.1f mm pad):" % (PTH_DRILL, PTH_PAD))
    for fp in sorted(board.GetFootprints(), key=lambda f: natural_key(f.GetReference())):
        sizes = {}
        for p in fp.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
                continue
            s = p.GetSize(pcbnew.F_Cu)
            key = (round(pcbnew.ToMM(p.GetDrillSize().x), 3), round(pcbnew.ToMM(s.x), 3), round(pcbnew.ToMM(s.y), 3))
            sizes.setdefault(key, []).append(p.GetNumber())
        for (drill, sx, sy), pads in sizes.items():
            ok = drill == PTH_DRILL and sx == PTH_PAD and sy == PTH_PAD
            print("   %-4s %-58s drill %.2f pad %.2f x %.2f  pads %s  %s"
                  % (fp.GetReference(), fp.GetFPIDAsString(), drill, sx, sy, ",".join(pads), "OK" if ok else "DIFFERS"))


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    if RULES_ONLY:
        set_rules(board)
        board.BuildConnectivity()
        if not pcbnew.SaveBoard(BOARD_FILE, board):
            sys.exit("SaveBoard failed")
        write_custom_rules()
        report(board)
        print("Saved", BOARD_FILE, "(rules only)")
        sys.stdout.flush()
        os._exit(0)
    removed = clear_layout(board)          # keep alive until exit (see clear_layout)
    print("Removed:", {k: len(v) for k, v in removed.items()})
    draw_outline(board)
    park_footprints(board)
    set_rules(board)
    board.BuildConnectivity()
    if not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")
    write_custom_rules()
    report(board)
    print("Saved", BOARD_FILE)
    sys.stdout.flush()
    # Skip interpreter teardown: freeing the removed items' Python wrappers only prints
    # hundreds of harmless "swig/python detected a memory leak" lines.
    os._exit(0)


if __name__ == "__main__":
    main()
