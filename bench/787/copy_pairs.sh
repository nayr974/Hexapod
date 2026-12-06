#!/usr/bin/env bash
# BRIEF 833: copy 787's blind pairs and their key to gx10-1's yardstick archive,
# where the console's Blind pairs card reads them. Run once from gx10-2 after
# the landing. The directory is mode 700 and the files 600; the console reads
# the key there and never sends it to the browser. Nothing is printed of the
# files' contents: only their sizes and hashes, compared on both boxes.
set -euo pipefail
src=/home/ryan/repos/Hexapod/bench/787/raw
dst=bench-archive/perception/yardstick/blind_pairs
ssh ryan@192.168.88.1 "umask 077 && mkdir -p ~/$dst && chmod 700 ~/$dst"
for f in pairs.jsonl pairs_key.json; do
  ssh ryan@192.168.88.1 "umask 077 && cat > ~/$dst/$f.tmp && chmod 600 ~/$dst/$f.tmp && mv ~/$dst/$f.tmp ~/$dst/$f" < "$src/$f"
done
(cd "$src" && sha256sum pairs.jsonl pairs_key.json)
ssh ryan@192.168.88.1 "cd ~/$dst && sha256sum pairs.jsonl pairs_key.json && stat -c '%a %s %n' . pairs.jsonl pairs_key.json"
