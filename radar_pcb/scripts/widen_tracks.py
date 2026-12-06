"""Widen 0.4 mm signal tracks to 0.5 mm and make 0.5 mm the Default net-class width.

Run with KiCad's bundled Python (KiCad must not have the board open):

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        scripts/widen_tracks.py [radar_pcb.kicad_pcb]

Lab notes: 0.4 mm is the fab's absolute minimum ("probably half of the tracks will not be
fabricated"); use 0.5, 0.8 or 1 mm. A segment is widened only if, at the new width, it still
keeps the 0.4 mm clearance to every other net's copper (tracks, vias, pads, copper text) on
its layer. Segments that would clash stay at 0.4 mm and are listed (KiCad page coordinates)
so they can be nudged by hand; check_layout.py flags them as narrower than their class.
GND tracks are left alone (the 0.4 mm U2 pin-2 fan-out sits between pins 0.35 mm apart).

Also sets DRC to ignore silkscreen checks (silk_over_copper, silk_overlap): the lab cannot
print silkscreen, and the markers would otherwise show as DRC markers when it is marked.
That severity lives in the .kicad_pro (JSON), edited directly after the board is saved.
Safe to rerun.
"""
import json
import os
import sys

import pcbnew

MM = pcbnew.FromMM
BOARD_FILE = sys.argv[1] if len(sys.argv) > 1 else "radar_pcb.kicad_pcb"
OLD_W, NEW_W = 0.4, 0.5
CLEARANCE = 0.4
IGNORE = ["silk_over_copper", "silk_overlap"]


def copper_items(board):
    """(net code, layer set test, shape getter) for everything copper on the board"""
    items = []
    for t in board.GetTracks():
        items.append(t)
    for f in board.GetFootprints():
        items.extend(f.Pads())
    for d in board.GetDrawings():
        if d.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
            items.append(d)
    return items


def clashes(seg, items, width):
    layer = seg.GetLayer()
    old = seg.GetWidth()
    seg.SetWidth(MM(width))
    shape = seg.GetEffectiveShape(layer)
    hits = []
    for o in items:
        if o is seg or not o.IsOnLayer(layer):
            continue
        net = o.GetNetCode() if hasattr(o, "GetNetCode") else 0
        if net == seg.GetNetCode():
            continue
        if shape.Collide(o.GetEffectiveShape(layer), MM(CLEARANCE) - 1):
            hits.append(o)
    seg.SetWidth(old)
    return hits


def describe(o):
    if o.GetClass() == "PAD":
        return "%s pad %s" % (o.GetParentFootprint().GetReference(), o.GetNumber())
    if o.GetClass() == "PCB_VIA":
        return "via [%s] at (%.2f, %.2f)" % (o.GetNetname(), pcbnew.ToMM(o.GetPosition().x), pcbnew.ToMM(o.GetPosition().y))
    if o.GetClass() == "PCB_TEXT":
        return "copper text '%s'" % o.GetText()
    return "%s [%s]" % (o.GetClass(), o.GetNetname() if hasattr(o, "GetNetname") else "")


def main():
    board = pcbnew.LoadBoard(BOARD_FILE)
    ns = board.GetDesignSettings().m_NetSettings
    ns.GetDefaultNetclass().SetTrackWidth(MM(NEW_W))
    ns.ClearAllCaches()
    board.SynchronizeNetsAndNetClasses(True)

    items = copper_items(board)
    segs = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() != "GND"
            and abs(pcbnew.ToMM(t.GetWidth()) - OLD_W) < 0.005]
    # Decide each segment against the board as it will be: widen the safe ones first, then
    # recheck the rest against them, until nothing changes.
    pending, widened = list(segs), 0
    while True:
        safe = [s for s in pending if not clashes(s, items, NEW_W)]
        if not safe:
            break
        for s in safe:
            s.SetWidth(MM(NEW_W))
            pending.remove(s)
            widened += 1
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.SaveBoard(BOARD_FILE, board):
        sys.exit("SaveBoard failed")

    pro = os.path.splitext(BOARD_FILE)[0] + ".kicad_pro"
    with open(pro) as f:
        data = json.load(f)
    sev = data["board"]["design_settings"]["rule_severities"]
    for k in IGNORE:
        sev[k] = "ignore"
    with open(pro, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")

    print("Default net class track width: %.1f mm" % NEW_W)
    print("Widened %d of %d signal segments from %.1f to %.1f mm" % (widened, len(segs), OLD_W, NEW_W))
    if pending:
        print("Left at %.1f mm (would come within %.1f mm of other copper at %.1f), KiCad page coordinates:"
              % (OLD_W, CLEARANCE, NEW_W))
        for s in pending:
            a, b = s.GetStart(), s.GetEnd()
            print("  %-16s %s (%.2f, %.2f) -> (%.2f, %.2f)  near %s"
                  % (s.GetNetname(), pcbnew.LayerName(s.GetLayer()), pcbnew.ToMM(a.x), pcbnew.ToMM(a.y),
                     pcbnew.ToMM(b.x), pcbnew.ToMM(b.y), ", ".join(describe(o) for o in clashes(s, items, NEW_W))))
    print("DRC severities set to ignore: %s (%s)" % (", ".join(IGNORE), pro))
    sys.stdout.flush()
    os._exit(0)                    # skip SWIG teardown (see phase1_setup.py)


if __name__ == "__main__":
    main()
