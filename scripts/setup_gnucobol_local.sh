#!/usr/bin/env bash
# Install GnuCOBOL into a user prefix WITHOUT root (sudo not available).
# Extracts the Ubuntu packages into ~/.local/gnucobol.
#
# Usage: scripts/setup_gnucobol_local.sh
set -euo pipefail

PREFIX="${VERICORE_GNucOBOL_PREFIX:-$HOME/.local/gnucobol}"
DEB_DIR="${VERICORE_DEB_DIR:-/tmp/opencode/cobol-debs}"

mkdir -p "$DEB_DIR" "$PREFIX"
cd "$DEB_DIR"

# gnucobol3 ships cobc; libcob4t64 is the runtime; libcob4-dev has libcob.h;
# libgmp-dev provides gmp.h (needed by generated arithmetic code).
apt-get download gnucobol3 libcob4t64 libcob4-dev libgmp-dev libgmp10

for f in ./*.deb; do
  dpkg-deb -x "$f" "$PREFIX"
done

echo "Installed under: $PREFIX"
"$PREFIX/usr/bin/cobc" --version | head -1 || true
echo "Add scripts/ to PATH (the wrapper sets COB_CONFIG_DIR / LD_LIBRARY_PATH)."
