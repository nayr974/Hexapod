#!/usr/bin/env bash
# Task 21 Part D.2. What `make units-install` does on a box where the unit
# names in ~/.config/systemd/user are SYMLINKS into the checkout -- which is
# how deploy/gx10-2/README.md installs that box's overlays
# (`systemctl --user link /home/ryan/repos/Hexapod/deploy/gx10-2/<unit>`).
#
# The recipe is `cp -v deploy/*.service $(UNIT_DIR)/` followed by `sed -i` on
# the copies. Neither `cp` nor `sed -i` is told about symlinks, so:
#   * `cp` FOLLOWS the link and writes THROUGH it -- the overlay file in the
#     git checkout is overwritten with gx10-1's shared unit; and then
#   * `sed -i` replaces the link with a regular file, so the damage is left in
#     the checkout and the installed unit is a detached copy.
# No systemd, no units, no repo: a two-file model of the same shapes, run in a
# temp directory. Nothing here touches this box's unit directory.
set -eu
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/repo/deploy/gx10-2" "$work/units"
echo "OVERLAY: /home/ryan/repos/Hexapod, binds the LAN address" > "$work/repo/deploy/gx10-2/stt-nemo-speech.service"
echo "SHARED:  /home/ryan/Repos/Hexapod, binds 127.0.0.1"       > "$work/repo/deploy/stt-nemo-speech.service"

echo "# before"
ln -s "$work/repo/deploy/gx10-2/stt-nemo-speech.service" "$work/units/stt-nemo-speech.service"
ls -l "$work/units/stt-nemo-speech.service" | sed "s|$work|WORK|g"
echo -n "  checkout overlay says: "; cat "$work/repo/deploy/gx10-2/stt-nemo-speech.service"

echo "# \$ cp -v deploy/*.service \$(UNIT_DIR)/"
cp "$work/repo/deploy/stt-nemo-speech.service" "$work/units/stt-nemo-speech.service"
echo -n "  checkout overlay NOW says: "; cat "$work/repo/deploy/gx10-2/stt-nemo-speech.service"

echo "# \$ sed -i -E ... \$(INSTALLED_UNITS)"
sed -i -E 's|/home/ryan/Repos/Hexapod|/home/ryan/repos/Hexapod|g' "$work/units/stt-nemo-speech.service"
ls -l "$work/units/stt-nemo-speech.service" | sed "s|$work|WORK|g"
echo -n "  checkout overlay is still clobbered: "; cat "$work/repo/deploy/gx10-2/stt-nemo-speech.service"
echo "# the link is gone (a regular file now), and the overlay in git is gx10-1's unit."
