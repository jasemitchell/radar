#!/bin/zsh
# Run DRC and export an image of the board.
#   scripts/snapshot.sh [board.kicad_pcb] [output dir]
# Writes <out>/drc.rpt, <out>/board.svg and, via macOS Quick Look, <out>/board.svg.png.
# The image is cropped to the board outline; set FULL=1 to export the whole page instead
# (for when footprints are parked off the board).
set -e
KICAD_CLI=${KICAD_CLI:-/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli}
BOARD=${1:-radar_pcb.kicad_pcb}
OUT=${2:-snapshots}
mkdir -p "$OUT"

"$KICAD_CLI" pcb drc --severity-error --severity-warning -o "$OUT/drc.rpt" "$BOARD" 2>/dev/null | grep -v '^$' || true
echo "DRC violations by type:"
grep -E '^\[' "$OUT/drc.rpt" | sed -E 's/^\[([a-z_]+)\].*/\1/' | sort | uniq -c || true

FIT=(--fit-page-to-board)
[[ -n "$FULL" ]] && FIT=()
"$KICAD_CLI" pcb export svg --mode-single $FIT --exclude-drawing-sheet \
    --layers F.Cu,B.Cu,F.Courtyard,Edge.Cuts -o "$OUT/board.svg" "$BOARD" 2>/dev/null
qlmanage -t -s 2000 -o "$OUT" "$OUT/board.svg" >/dev/null 2>&1 || echo "PNG conversion failed; open $OUT/board.svg"
echo "Image: $OUT/board.svg"
