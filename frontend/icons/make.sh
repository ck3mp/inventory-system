#!/bin/sh
# Makes the PNG icons in public/ from public/favicon.svg and icons/full-bleed.svg.
# Run it after changing either SVG, and commit the PNGs. Needs Inkscape.
set -eu
cd "$(dirname "$0")/.."
png() { inkscape "$1" --export-width="$2" --export-height="$2" --export-filename="$3" 2>/dev/null; }
png icons/full-bleed.svg 180 public/apple-touch-icon.png
png icons/full-bleed.svg 512 public/icon-maskable-512.png
png public/favicon.svg 192 public/icon-192.png
png public/favicon.svg 512 public/icon-512.png
