#!/usr/bin/env bash
# =====================================================================
# TASK 55 -- THE RECEIVER.  The two receipts of the swap window, on
# gx10-1: the 167.20 GiB EXL3 checkpoint, then the image tar.
#
# Written on gx10-1, 2026-09-20.  Sibling of, and deliberately shaped
# like, deploy/qwen38-exl3-recreate.sh -- literal values, deviations
# argued in this header, a DRY_RUN that does nothing, a preflight that
# refuses.
#
# *** THE SWAP WINDOW IS NOT OPEN.  NOTHING WAS FETCHED OR LOADED. ***
#
#   Its author fetched nothing, loaded nothing, stopped nothing and
#   committed nothing.  The ONE filesystem change made outside this
#   file's own scratch harness is `mkdir -p` of the EMPTY target
#   directory named below, which lands no bytes.  Ryan commits this.
#
#   *** BUT IT WAS DRY-RUN, AND IT WAS SEEN TO FAIL. ***  A script
#   published unrun is a claim, not an artefact
#   (bench/50/gx10-1/render-run-gx10-2.sh, published unrun, failed on
#   the other box for a quoting fault `bash -n` cannot catch), and a
#   check that has never said no is not a check.  Exactly what was run,
#   and what it printed, is at "WHAT WAS EXERCISED" at the end of this
#   header -- along with what was NOT, which is most of the real run.
#
# =====================================================================
# WHAT THIS FILE IS, AND WHAT IT IS NOT
# =====================================================================
# It is steps 2 to 5 of the window.  It is NOT step 1 (stopping the
# engine) and it is NOT step 6 (the recreate).
#
#   1. Engine down.  THE OUTAGE BEGINS.  *** NOT THIS FILE. ***
#      This file REFUSES to run while the engine container is up (see
#      the ENGINE_MUST_BE_DOWN guard): a 167 GiB write to this NVMe
#      evicts the page cache the n-gram table lives in, which CLAUDE.md
#      permits only with the engine down.  It refuses; it does not stop
#      it.  Stopping the robot's engine is an announced operator step.
#   2. RECEIPT ONE   `qwen38-exl3-receive.sh checkpoint`
#   3. THE BLOCKING HANDSHAKE.  *** NOT THIS FILE EITHER. ***  This file
#      PRINTS the sentence; a person sends it.  gx10-2 deletes its only
#      copy on that word and only then runs the `docker save`.
#   4. RECEIPT TWO   `TAR_SHA256=... qwen38-exl3-receive.sh image`
#   5. THE RECREATE  deploy/qwen38-exl3-recreate.sh -- ALREADY WRITTEN.
#      *** DO NOT DUPLICATE IT HERE. ***  This file starts nothing,
#      stops nothing and removes no container, ever.
#
# The handshake is why this is TWO SUBCOMMANDS and not one run.  A
# single run that fetched the checkpoint and then waited for a tar that
# does not exist yet would be a script holding a blocking human step
# inside itself, and the step in the middle is the one where the other
# box destroys its only copy.  `both` is accepted ONLY under DRY_RUN=1,
# so the structure of the window is enforced by the interface.
#
# =====================================================================
# THE SOURCE OF TRUTH IS NOT THIS SCRIPT'S AUTHOR
# =====================================================================
#   bench/55/gx10-2/A3-checkpoint-MANIFEST.sha256  -- the manifest, and
#     the ONLY thing verified against.  It is READ AT RUN TIME from the
#     repo, not copied into this file, so the two cannot drift.
#   docs/results/55-exl3-swap.md A.3  -- the mandatory cache layout, the
#     real-files-not-symlinks requirement, the 167.20 GiB correction.
#   docs/results/55-exl3-swap.md A.6  -- the image: id 34f4e457…, 57
#     layers, base 32, +25, and the three size columns.
#   docs/results/19-two-box-speech.md:1954-2084 and
#     bench/50/gx10-2/serve-payloads.sh -- the link address.
#
# EVERY value below that is not called out as a choice was copied from
# one of those, literally.  Do not re-derive any of it.
#
# =====================================================================
# *** VERIFY AGAINST THE COMMITTED SOURCE MANIFEST.  NOTHING ELSE. ***
# =====================================================================
# Not a manifest generated here.  Not a manifest gx10-2 sends beside the
# files.  Not `sha256sum -c` on anything that arrived over the link.
# The manifest's own header says why, and it is the whole reason the
# file exists:
#
#     "a truncated file verifies perfectly against a hash of itself"
#
# That download was interrupted at 94 % and resumed.  A hash taken from
# what landed describes THE TRANSFER, not THE MODEL.
#
# BUT THE MANIFEST IS NOT ONE THING, AND THIS FILE REFUSES TO PRETEND IT
# IS.  It has three populations and they are NOT equally strong.  This
# script tiers every file and says the tier out loud on every line.
#
# *** THE CHAIN, STATED AS IT IS.  IT IS NOT "37 OF 37 VERIFIED AGAINST
#     THE SOURCE", AND THAT IS THE SENTENCE IT WILL BE SUMMARISED INTO
#     IF NOBODY WRITES THE TRUE ONE DOWN. ***
#
#   TIER 1 -- 25 files, "hub" -- THE STRONG ONES.
#     sha256 is the hub's own `lfs.oid` from the HF tree API, computed
#     before any byte of ours moved.  A fault anywhere in the chain
#     (hub -> gx10-2 -> the link -> here) is caught.  22 shards +
#     model.safetensors.index.json + quantize_config.json +
#     tokenizer.json.  179,516,995,539 B of the 179,527,123,742 B total.
#
#   TIER 2 -- 10 files, "release-manifest" -- BETTER THAN A TRANSFER
#     CHECK, WEAKER THAN THE 25, AND SAID SO ON EVERY LINE.
#     LICENSE, README.md, chat_template.jinja, config.json,
#     generation_config.json, merges.txt, preprocessor_config.json,
#     tokenizer_config.json, video_preprocessor_config.json, vocab.json.
#     The hub stores these as git blobs with a SHA-1 oid, so there is no
#     hub sha256 to have.  Their hashes come from the checkpoint's OWN
#     release-manifest.json (schema qflashrt.exl3-release.v1), which
#     agrees with the hub on all 25 files where both carry a sha256 --
#     zero disagreements, no size conflicts.  That corroboration is real.
#
#     *** BUT THESE TEN ARE VERIFIED AGAINST A SOURCE WE RECEIVED, AND
#         THE FILE VOUCHING FOR THEM IS ONE OF THE TWO THAT CAN ONLY BE
#         TRANSFER-CHECKED. ***  release-manifest.json's own integrity
#     rests on tier 3, and a file whose integrity rests on a transfer
#     check cannot confer more than that on the hashes it carries.
#
#   TIER 3 -- 2 files, "transfer-only" -- .gitattributes and
#     release-manifest.json itself.  Hashed on gx10-2 from the completed
#     copy and MARKED AS SUCH.  They verify the gx10-2 -> here hop and
#     NOT the hub -> gx10-2 hop.  They are the part that could inherit a
#     transfer fault and still pass.
#
#   So: 25 source, 10 corroborated-but-derived, 2 transfer-only.
#   NOT 37 verified against the source.  A good position -- far better
#   than the five unhashed files this file was first written against --
#   and not the same claim.
#
#   THE UNHASHED TIER IS NOW EMPTY, AND ITS REFUSAL STAYS ANYWAY.
#     When this file was written the committed manifest carried five
#     files as comments -- "MISSING LOCALLY, cannot hash" -- with a size
#     and no hash, and this script refused the handshake sentence on
#     them (exit 23).  gx10-2 amended the manifest (dd3240b0 / 93ae9cfe)
#     and those five now carry tier-2 hashes; the count is read from the
#     manifest at run time, so the refusal simply does not fire.
#     *** IT IS KEPT DELIBERATELY.  A FUTURE MANIFEST COULD REGRESS. ***
#     A guard removed because the condition cleared is a guard that will
#     not be there the second time.  The output says, on every clean
#     run, that it did not fire and why -- a silent guard and an absent
#     one look identical, which is the whole of CLAUDE.md's
#     reader-with-no-writer family of faults.
#
# *** SIZES NOW COME FROM bench/55/gx10-2/A3-checkpoint-SIZES.tsv. ***
#   All 37 files carry a size there, so "compare sizes as well as
#   hashes" finally runs on EVERY FILE rather than on 30 of 37.  The
#   manifest's own header also lists 37 sizes now; the two are
#   CROSS-CHECKED at run time and a disagreement REFUSES (exit 3),
#   because an amendment that touched one file and not the other is
#   exactly the drift the cross-check is for.  Totals:
#     179,527,123,742 B = 167.20 GiB, which is 3,378,873 B MORE than the
#     179,523,744,869 the old manifest implied -- the five previously
#     unhashed files are now counted properly.
#
#     destroys the other copy.
#
# =====================================================================
# THE DELIBERATE DEVIATIONS, EACH WITH ITS REASON
# =====================================================================
#
# 1. *** DRY_RUN=1 EXITS NON-ZERO WHEN VERIFICATION FAILS. ***
#    The sibling recreate's dry run exits 0 with its preflight in report
#    mode, because before the window the image and the checkpoint are
#    EXPECTED to be absent and a refusal would be noise.
#
#    THIS FILE IS THE OPPOSITE, ON PURPOSE.  The point of dry-running it
#    tonight, against an EMPTY target directory, is to SEE THE FAILURE
#    PATH RUN: 37 files reported missing, and a non-zero exit.  CLAUDE.md
#    is explicit -- "a check is seen to fail before it is trusted" -- and
#    the list of checks that passed for ever because nobody ever failed
#    them (pcm_sec vs pcm_seconds, present_duration_s vs present_s, the
#    `is` on a bound method) is long enough.  A verifier that has never
#    said no is not a verifier.
#
#    So: the PREFLIGHT reports rather than enforces under DRY_RUN (the
#    engine is up tonight and that is correct), but THE VERIFICATION
#    ITSELF IS THE REAL ONE, run read-only against whatever is on disk,
#    and its exit code is real.  Expect 20 tonight.
#
# 2. THE FETCH IS SERIAL.  ONE FILE AT A TIME, ONE STREAM.
#    Not a choice about throughput; three reasons, none of them speed:
#      a. THE LINK IS THE ROBOT'S SPEECH PATH.  192.168.200.0/30 carries
#         the STT at :18801 and the TTS at :8013 on gx10-2 (results 33,
#         results 34).  The engine is down, so Ryan is not mid-turn --
#         but the speech units are up and a parallel fetch is a wider
#         claim on a link somebody else is using.
#      b. A PARALLEL FETCH BUYS LITTLE ON ONE STREAM and costs a state
#         that is hard to reason about: with N in flight, an interrupt
#         leaves N partial files instead of one, and the question "which
#         file is short" has N answers.
#      c. ONE FILE AT A TIME MEANS ONE FILE'S WORTH OF DOUBT.  Verified
#         immediately after it lands, while the URL is still on screen.
#    `hf download --max-workers 8` on gx10-2 is what produced the 94 %
#    interrupt and the 37.87 GB of dead partials A.3 had to hunt down by
#    content hash.  We are not repeating the shape of that.
#
# 3. *** NEVER RESUME A PARTIAL FILE.  DELETE AND REFETCH WHOLE. ***
#    There is no `curl -C -` in this file and there must never be.  A
#    resumed file is PRECISELY the fault the source manifest exists to
#    catch: byte 0 to N from one attempt, N onward from another, and a
#    hash of the result verifies against nothing but itself.  Every
#    fetch goes to `<name>.part`, is verified THERE, and is moved into
#    place only on a pass -- so a partial never occupies the final name
#    and can never be mistaken for one.  Refetching 8 GB is minutes;
#    being wrong about 8 GB costs the window and gx10-2's copy is gone.
#
# 4. SIZE FIRST, THEN HASH -- AND A SIZE MISMATCH IS REPORTED EVEN IF
#    THE HASH NEVER RUNS.  The manifest says it: "a hash catches
#    corruption, a size catches truncation before you spend the hash".
#    167 GiB of sha256 at the 2,192 MB/s this box measured on CACHED
#    data is already minutes, and this reads cold off NVMe.  The size
#    check is free and catches the likeliest fault.  Both are reported
#    per file; neither substitutes for the other.
#
# 5. `sha256sum -c` IS NOT USED, though the manifest's header suggests
#    it.  Three things it cannot do and this file must: tier the lines
#    (it would pass a tier-2 line as silently as a tier-1 one), check
#    the size, and refetch exactly the file that failed.  The hashes
#    compared are the manifest's own, read from the manifest at run
#    time; only the comparison is ours.
#
# 6. NO `docker rmi`, NO `docker system prune`, NO `rm -rf` OF ANY
#    CHECKPOINT.  Both images and both checkpoints stay until Ryan has
#    judged -- that is the way back's margin.  The ONLY thing this file
#    deletes is the image tar it fetched itself, after `docker load`
#    succeeded, and its own `.part` files.
#
# =====================================================================
# THE LINK, AND WHY THE SCRIPT REFUSES ANY OTHER ADDRESS
# =====================================================================
# gx10-1 is 192.168.200.1, gx10-2 is 192.168.200.2, on a two-address
# /30 over enp1s0f0np0 at MTU 9000 (results 19:1954-2084).  The
# precedent for serving over it is gx10-2's own
# bench/50/gx10-2/serve-payloads.sh, which binds 192.168.200.2 and says
# why: that box also carries 10.0.0.45 and 10.0.0.46 on the house LAN.
#
# So SRC_HOST is pinned to 192.168.200.2 and the script REFUSES any
# other host in SRC_BASE (exit 4).  Named refusals, not a general rule:
#   * 10.0.0.x  -- the house LAN.  Not the path for 167 GiB and not the
#     interface gx10-2 was asked to publish on.
#   * 192.168.88.2 -- THE PI.  We never contact it.  This file has no
#     business anywhere near the robot's head link.
#   * anything else -- if the address changes, change it HERE, in the
#     open, and say so.
#
# *** THE PORT IS NOT ESTABLISHED AND THE DEFAULT IS A GUESS. ***
# Nothing in our notes fixes the port gx10-2 will serve on -- A.5 says
# only "link address only".  SRC_PORT defaults to 8055 because it is
# free here and unused in the repo; IT MUST BE CONFIRMED WITH gx10-2
# BEFORE THE WINDOW.  The dry run prints every URL in full so the
# mistake is visible before it matters, and a wrong port fails on the
# FIRST file with a clean curl error, not at 94 %.
#
# gx10-2 downloaded with `--local-dir /out` onto /var/tmp/t55-exl3
# (A.3's own `docker run`), so the 37 files are FLAT at the top of the
# directory it serves.  SRC_BASE is that directory's URL and the URLs
# are SRC_BASE + the manifest's own filename, nothing else.
#
# =====================================================================
# THE TARGET, AND WHY THE LAYOUT IS NOT NEGOTIABLE
# =====================================================================
# A.3: gx10-1 must place the files at
#   $HF_CACHE/hub/models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/
#     snapshots/73a050c27b8c488c65acd6d1c74e45ff02be5fab/
# "or start.sh will refuse with Missing checkpoint".  We do not run
# start.sh, but A.4's container-side model path is built from exactly
# this shape and the recreate script hard-codes it; a divergent layout
# here makes our argv and the recipe's stop describing the same thing.
#
# *** REAL FILES.  NOT A SYMLINK FARM. ***  A.3 used `--local-dir`
# rather than `snapshot_download` for this reason -- "a symlink farm is
# the wrong thing to serve over a link" -- and a symlinked snapshot
# breaks inside the container, where blobs/ may not be on the same
# relative path.  THIS SCRIPT REFUSES if the snapshot directory, or any
# entry under it, is a symlink (exit 5), before and after the fetch, in
# both modes.  Do not fix a symlink finding by bind-mounting blobs/.
#
# =====================================================================
# THE ARITHMETIC.  BOTH RECEIPTS, WORST CASE, PRINTED EVERY RUN.
# =====================================================================
# gx10-1 reads 348.4 GiB free after tonight's reclaim (df -B1 on
# /dev/nvme0n1p2, 2026-09-20: 374,108,446,720 B avail of 982,819,848,192,
# 60 % used).  ONE ext4 pool carries /, /var/lib/docker, /var/tmp and
# /home/ryan, so the checkpoint, the tar and the loaded layers all
# compete.  `stat -c %d` reads 66306 for /, /var/tmp and /var/lib/docker
# alike; the script re-reads this at run time rather than trusting the
# sentence.
#
# RECEIPT ONE needs 179,527,123,742 B = 167.20 GiB, summed at run time
# from A3-checkpoint-SIZES.tsv's 37 rows -- NOT a figure typed in from
# prose, and no longer a figure covering only 30 of 37 files.  That is
# 3,378,873 B MORE than the 179,523,744,869 the first manifest implied;
# the five files it could not hash were not in its size table either.
# UNSIZED_ALLOWANCE is NOT USED while every file is sized, and the
# arithmetic prints a 0 for it rather than quietly padding.
#     167.20 GiB + 10 GiB reserve = 177.20 GiB needed
#     348.4 free -> about 171 GiB of margin.  It fits comfortably.
#
# RECEIPT TWO, AND *** THE PLACE THIS FILE DISAGREES WITH ITS BRIEF ***:
#
#   The brief says the image is "+25 layers over the base we already
#   hold, so `docker load` adds about 9.9 GB".  THE BASE IS NOT ON THIS
#   BOX.  A.2 says vllm/vllm-openai@sha256:fc120ece… (30.6 GB, tagged
#   qwen38-flash-next) is on GX10-2.  Read here 2026-09-20:
#     docker images --format '{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}'
#       qwen38-flash-dgx:video-embeds-2  064c6c1eab08  20.7GB
#       qwen38-flash-dgx:latest          92f31d96618b  20.7GB
#       ros:jazzy-ros-base, alpine:3, nvcr.io/nvidia/cuda:13.0.1-base
#     docker image inspect qwen38-flash-dgx:video-embeds-2
#       -> 61 layers, 20,695,738,855 B
#   61 layers and 20.7 GB is a DIFFERENT LINEAGE from the 32-layer,
#   30.6 GB base the EXL3 image was built on.  Whether any layer is
#   shared CANNOT BE KNOWN UNTIL `docker load` PRINTS WHAT IT SKIPPED --
#   which is exactly why the brief asks for that output, and this file
#   saves it verbatim to bench/.
#
#   So the precheck PLANS ON THE WORST CASE: every one of the 57 layers
#   new, the tar kept through the load.  A header that promises a 9.9 GB
#   delta and delivers 30.8 is worse than one that promises 30.8.
#     tar            ~30.8 GB  (A.6's `docker images` SIZE column, which
#                    is the sum of layer sizes and therefore the right
#                    column for a save; .Size 9.08 GiB and df -v UNIQUE
#                    9.888 GB are the other two and both understate it)
#     load adds      ~30.8 GB  worst case, nothing shared
#     peak           ~61.6 GB, plus the 10 GiB reserve
#   Free after receipt one is about 194.6 GB, so the worst case leaves
#   roughly 122 GB.  It fits with room; the margin is printed anyway,
#   because a printed margin is how the next person learns the real
#   delta from the load's own output.
#
#   TAR_BYTES may be passed if gx10-2 states the real size; then the
#   estimate is not used and the line says which it used.
#
# PAGE CACHE: 167 GiB in and 167 GiB read straight back for the hashes
# evicts essentially everything, twice.  Harmless HERE -- the engine is
# down and the checkpoint it used is being replaced -- and forbidden
# with the engine up, which is what the ENGINE_MUST_BE_DOWN guard is.
#
# =====================================================================
# WHAT WAS EXERCISED, 2026-09-20, ON gx10-1.  Nothing was fetched.
# =====================================================================
# `bash -n` parses and proves nothing about behaviour -- that is the gap
# the render-run-gx10-2.sh fault fell through.  So the refusal paths
# were DRIVEN, and the pass path was driven too, against a throwaway
# harness in the session scratchpad (a fabricated 37-entry manifest of
# the real one's shape and 37 files of a few bytes each, under an
# overridden HF_CACHE).  NO CHECKPOINT BYTE WAS WRITTEN and the real
# target directory was empty before and after.  The harness was removed.
#
#   DRY_RUN=1 ... checkpoint, against the REAL empty target, AFTER the
#   manifest was amended (dd3240b0 / 93ae9cfe)
#       -> 37 hashed files with 37 sizes, tiered 25 hub / 10 relman /
#          2 transfer-only, NO unhashed tier; 37 MISSING and nothing
#          else; "0 size+sha256 ok, 0 size-only, 37 missing, 0 wrong
#          size, 0 wrong hash of 37"; the handshake NOT printed;
#          *** exit 20 ***.  This is the run Ryan repeats.
#
#   The runs below were against the FIRST manifest, the one with five
#   unhashed files, and they are kept because they are the only time
#   the exit-23 refusal has been seen to fire -- it cannot fire against
#   the manifest as it now stands, and a guard whose firing is only
#   asserted is the fault this project keeps finding.
#   DRY_RUN=1 ... image, with and without TAR_SHA256
#       -> both precheck arithmetics printed; the missing-sha refusal
#          reported; exit 24 (a preflight would refuse: the engine is up
#          and gx10-2 has not saved the tar yet).
#   the harness, four faults planted on purpose
#       -> SIZE-BAD on a truncated tier-1 file, with "hash not attempted";
#          HASH-BAD on a tier-1 file of the SAME SIZE (the fault a size
#          check cannot see); HASH-BAD on a tier-2 file (no size to
#          check); MISSING on a deleted one; NO-HASH on all five tier-3.
#          "28 verified, 5 size-only, 1 missing, 1 wrong size, 2 wrong
#          hash of 37"; exit 20.
#   the harness, repaired      -> "32 verified, 5 size-only"; the
#          handshake REFUSED for the five unhashed; *** exit 23 ***.
#   the harness, ACCEPT_UNHASHED=1 -> the sentence printed, WITH the
#          five named inside it; exit 0.
#   SRC_BASE on the house LAN / the Pi / an unknown host -> exit 4, each.
#   no subcommand, a bogus one, and `both` outside a dry run -> exit 2.
#   a manifest that does not describe 37 files -> exit 3.
#
#   AND, against a SECOND harness built in the AMENDED shape (25 hub /
#   10 relman / 2 transfer-only markers, a 37-row TSV, 37 tiny files):
#     all present and correct -> "37 size+sha256 ok, 0 size-only, 0
#          missing, 0 wrong size, 0 wrong hash"; the exit-23 block
#          printed "THE UNHASHED REFUSAL DID NOT FIRE, AND WHY"; the
#          sentence printed with the 25/10/2 chain inside it; exit 0.
#     a TSV row count other than 37            -> exit 3
#     37 rows but one name the manifest does not hash -> exit 3, naming it
#     a size the manifest header and the TSV disagree on -> exit 3,
#          naming the file and both figures
#     a hash line before any tier marker       -> exit 3
#   a symlink planted in the target -> the A.3 refusal fired.
#   RESERVE_BYTES set absurdly high -> the free-space refusal fired.
#
# Two faults were avoided BY READING and are named so a reader can
# confirm the absence: there is no `| grep -q` anywhere (under
# `set -o pipefail` it returns 141 on a SUCCESSFUL match), and there is
# no `curl -C -` anywhere (deviation 3).
#
# =====================================================================
# WHAT IS *NOT* VERIFIED.  READ THIS BEFORE TRUSTING ANYTHING ABOVE.
# =====================================================================
#  * THE FETCH ITSELF HAS NEVER RUN.  No curl in this file has been
#    executed against gx10-2 or anything else.  The URLs are printed,
#    not proven; the first real GET is the first test of the port, the
#    serving directory and the filenames together.
#  * `docker load` HAS NEVER RUN from this file, nor has the tar's
#    sha256 check, nor the tar delete, nor the read-back of the loaded
#    image's id.  Receipt two's code path is READ, not driven.
#  * THE ENGINE-DOWN REFUSAL WAS SEEN ONLY IN REPORT MODE.  Under
#    DRY_RUN it prints FAIL; its `exit 7` has not run, because running
#    it would have meant a real run beside a live engine.
#  * THE per-file SKIP PATH of the real run (present + verifies ->
#    skipped) was driven only through verify_one in the harness, not
#    through the fetch loop that calls it.
#  * THE PORT IS A GUESS (see THE LINK).  The address is not.
#  * gx10-2's SERVING DIRECTORY IS INFERRED from A.3's `--local-dir
#    /out` -> /var/tmp/t55-exl3, not read from gx10-2.  If it serves a
#    parent directory the URLs need a path segment; SRC_BASE takes one.
#  * `docker load`'s EXACT WORDING FOR A SKIPPED LAYER IS NOT VERIFIED
#    ON THIS DAEMON (29.2.1).  The counts printed are a convenience;
#    THE RECORD IS THE VERBATIM OUTPUT saved to bench/.  Read the file,
#    not the count, if the two ever disagree.
#  * THE TAR'S SIZE AND SHA256 ARE gx10-2's TO SUPPLY.  TAR_SHA256 has
#    NO DEFAULT and the script refuses without it (exit 8).  An invented
#    default would be a lie the verifier would then enforce.
#  * THE FIVE TIER-3 FILES ARE UNVERIFIABLE with the manifest as
#    committed.  See TIER 3 above.  This is the largest open item in
#    this file.
#  * NOTHING HERE IS A THROUGHPUT CLAIM.  The link has not been measured
#    for this transfer and no minutes are quoted anywhere.
# =====================================================================
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BENCH_DIR="${BENCH_DIR:-$REPO_DIR/bench/55/gx10-1}"

# ---------------------------------------------------------------------
# THE MANIFEST.  The committed source manifest, read at run time.
# ---------------------------------------------------------------------
MANIFEST="${MANIFEST:-$REPO_DIR/bench/55/gx10-2/A3-checkpoint-MANIFEST.sha256}"
# *** SIZES COME FROM THE TSV, NOT FROM THE MANIFEST'S HEADER. ***  All
# 37 carry one there, so the size check runs on every file.  The
# manifest's header also lists 37 sizes; the two are cross-checked and a
# disagreement refuses (exit 3).
SIZES_TSV="${SIZES_TSV:-$REPO_DIR/bench/55/gx10-2/A3-checkpoint-SIZES.tsv}"
EXPECT_FILES=37          # A.3: "37 files".  Both files must describe 37.
EXPECT_HUB=25            # sha256 from the hub's LFS oid          -- tier 1
EXPECT_REL=10            # sha256 from the checkpoint's own release-manifest.json
                         #   (hub-corroborated on all 25 shared)  -- tier 2
EXPECT_XFER=2            # hashed on gx10-2, transfer check only  -- tier 3
                         #   .gitattributes and release-manifest.json itself
EXPECT_NOHASH=0          # *** NOW ZERO.  The refusal below STAYS anyway. ***

# ---------------------------------------------------------------------
# THE LINK.  Address from our notes; port NOT established -- see header.
# ---------------------------------------------------------------------
SRC_HOST_REQUIRED=192.168.200.2                  # results 19; serve-payloads.sh
# *** STILL UNCONFIRMED. ***  gx10-2 says it is bound on
# 192.168.200.2:8055 only -- but that reached us through a relay, and a
# port is not marked confirmed on a relay.  THE FIRST FETCH CONFIRMS IT
# OR FAILS CLEANLY ON THE FIRST FILE, which is the failure shape it was
# chosen for: a wrong port costs one curl error, not 94 % of 167 GiB.
SRC_PORT="${SRC_PORT:-8055}"                     # *** UNCONFIRMED. ***
SRC_BASE="${SRC_BASE:-http://${SRC_HOST_REQUIRED}:${SRC_PORT}/}"

# ---------------------------------------------------------------------
# THE TARGET.  A.3's mandatory cache layout, real files, no symlinks.
# ---------------------------------------------------------------------
HF_CACHE="${HF_CACHE:-/var/tmp/hf-qwen28}"
MODEL_REPO_DIR=models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1
MODEL_REV=73a050c27b8c488c65acd6d1c74e45ff02be5fab
SNAP_HOST="$HF_CACHE/hub/$MODEL_REPO_DIR/snapshots/$MODEL_REV"

# ---------------------------------------------------------------------
# RECEIPT TWO.  NO DEFAULT SHA.  See the header.
# ---------------------------------------------------------------------
TAR_SHA256="${TAR_SHA256:-}"                     # gx10-2 supplies it.  REQUIRED.
TAR_NAME="${TAR_NAME:-spark-exl3-qwen3.8-flash-next-local.tar}"
TAR_DIR="${TAR_DIR:-/var/tmp/t55-exl3-image}"
TAR_BYTES="${TAR_BYTES:-}"                       # optional; gx10-2 may state it
TAR_BYTES_ASSUMED=30800000000                    # A.6 `docker images` SIZE 30.8 GB
LOAD_ADDS_ASSUMED=30800000000                    # WORST CASE: nothing shared
IMAGE_TAG_EXPECTED="${IMAGE_TAG_EXPECTED:-spark-exl3-qwen3.8-flash-next:local}"
IMAGE_ID_EXPECTED="${IMAGE_ID_EXPECTED:-sha256:34f4e457cc505d7ed622b5d4f2ad8bdd713a1114d5d110dd049d5a6f4671bbe5}"  # A.6

# ---------------------------------------------------------------------
# GUARDS AND ALLOWANCES
# ---------------------------------------------------------------------
ENGINE_NAME="${ENGINE_NAME:-qwen38-flash}"
ENGINE_MUST_BE_DOWN="${ENGINE_MUST_BE_DOWN:-1}"  # CLAUDE.md's page-cache rule
RESERVE_BYTES="${RESERVE_BYTES:-10737418240}"    # 10 GiB, never planned into
# Used ONLY if some file has no size.  With the TSV that is none, and
# the arithmetic says so; it is kept for a manifest that regresses.
UNSIZED_ALLOWANCE="${UNSIZED_ALLOWANCE:-67108864}"  # 64 MiB, per-run, if needed
ACCEPT_UNHASHED="${ACCEPT_UNHASHED:-0}"          # tier 3 -- see the header
CURL_OPTS_BASE=( --fail --show-error --silent --location
                 --connect-timeout 10 --max-time 0 --retry 0 )
# NO `-C -`.  DEVIATION 3.  If you are about to add one, read it first.

DRY="${DRY_RUN:-0}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"

# =====================================================================
# SMALL HELPERS
# =====================================================================
say()  { printf '%s\n' "$*"; }
die()  { local c="$1"; shift; printf '!! %s\n' "$*" >&2; exit "$c"; }
gib()  { awk -v b="${1:-0}" 'BEGIN{printf "%.2f GiB", b/1073741824}'; }
gb()   { awk -v b="${1:-0}" 'BEGIN{printf "%.2f GB",  b/1000000000}'; }

# df on the nearest ancestor that exists, so a not-yet-created directory
# still gets a true answer.
avail_bytes() {
  local p="$1"
  while [ ! -e "$p" ] && [ "$p" != "/" ]; do p="$(dirname "$p")"; done
  df -B1 --output=avail "$p" 2>/dev/null | tail -n 1 | tr -d ' '
}
dev_of() {
  local p="$1"
  while [ ! -e "$p" ] && [ "$p" != "/" ]; do p="$(dirname "$p")"; done
  stat -c %d "$p" 2>/dev/null || echo "?"
}
dir_bytes() { du -sb "$1" 2>/dev/null | cut -f1 || echo 0; }

# =====================================================================
# THE MANIFEST PARSER
# =====================================================================
# Emits one normalised record per line.  Portable awk: no gensub, no
# three-argument match, no interval quantifiers.  The tier is decided by
# WHICH SIDE OF THE MANIFEST'S OWN MARKER a hash line falls on, so the
# manifest keeps ownership of that distinction too.
declare -A MAN_HASH MAN_TIER MAN_SIZE MAN_HSIZE
MAN_NAMES=(); TSV_NAMES=()
N_HUB=0; N_REL=0; N_XFER=0; N_NOHASH=0; N_UNMARKED=0

parse_manifest() {
  [ -r "$MANIFEST" ]  || die 3 "manifest not readable: $MANIFEST"
  [ -r "$SIZES_TSV" ] || die 3 "sizes TSV not readable: $SIZES_TSV
   Sizes come from this file, not from the manifest's header -- all 37
   carry one there, so the size check runs on every file."

  # -- pass 1: the hash lines, tiered by the manifest's own markers ------
  local kind name a b
  while read -r kind name a b; do
    case "$kind" in
      HASH) MAN_HASH["$name"]="$a"; MAN_TIER["$name"]="$b" ;;
    esac
  done < <(awk '
    /^#[ \t]*---[ \t]*sha256 from the hub/                              { tier="hub";      next }
    /^#[ \t]*---[ \t]*source sha256/                                    { tier="hub";      next }
    /^#[ \t]*---[ \t]*sha256 from the checkpoint.s own release-manifest/ { tier="relman";   next }
    /^#[ \t]*---[ \t]*NOT source-verified/                              { tier="transfer"; next }
    (NF == 2 && length($1) == 64 && $1 ~ /^[0-9a-f]+$/) {
      print "HASH", $2, $1, (tier == "" ? "UNMARKED" : tier); next
    }
  ' "$MANIFEST")

  # -- the manifest header sizes, kept ONLY to cross-check the TSV -------
  # Accepts both shapes this manifest has used: "#  <n>  <name>" and the
  # older "#  <n> B  <name>".  A line is taken only if <name> already has
  # a hash, so no prose line can be mistaken for a size.
  while read -r name a; do
    [ -n "${MAN_HASH[$name]:-}" ] && MAN_HSIZE["$name"]="$a"
  done < <(awk '
    ($1 == "#" && NF == 3 && $2 ~ /^[0-9]+$/)                { print $3, $2; next }
    ($1 == "#" && NF == 4 && $3 == "B" && $2 ~ /^[0-9]+$/)   { print $4, $2; next }
  ' "$MANIFEST")

  # -- the TSV: THE AUTHORITY for size --------------------------------
  local sz pth
  while IFS=$'\t' read -r sz pth; do
    case "$sz" in \#*|"") continue ;; esac
    [ -n "$pth" ] || continue
    MAN_SIZE["$pth"]="$sz"
    TSV_NAMES+=("$pth")
  done < "$SIZES_TSV"

  local n
  for n in "${!MAN_TIER[@]}"; do MAN_NAMES+=("$n"); done
  IFS=$'\n' MAN_NAMES=($(printf '%s\n' "${MAN_NAMES[@]}" | sort)); unset IFS

  for n in "${MAN_NAMES[@]}"; do
    case "${MAN_TIER[$n]}" in
      hub)      N_HUB=$((N_HUB+1)) ;;
      relman)   N_REL=$((N_REL+1)) ;;
      transfer) N_XFER=$((N_XFER+1)) ;;
      UNHASHED) N_NOHASH=$((N_NOHASH+1)) ;;
      UNMARKED) N_UNMARKED=$((N_UNMARKED+1)) ;;
    esac
  done
}

# The manifest is an input, so it is checked like one.  A manifest that
# has drifted is caught HERE, before 167 GiB moves against it.
assert_manifest() {
  local n="${#MAN_NAMES[@]}" t="${#TSV_NAMES[@]}"

  [ "$N_UNMARKED" -eq 0 ] || die 3 \
    "$N_UNMARKED hash line(s) in the manifest fall BEFORE any tier marker.
   $MANIFEST
   This parser tiers by the manifest's own '# --- ... ---' markers, so an
   unmarked hash has no tier and this file will not guess one.  Either
   the markers changed wording again or a hash was appended past them."

  [ "$n" -eq "$EXPECT_FILES" ] || die 3 \
    "the manifest carries $n hashed files, expected $EXPECT_FILES (A.3: '37 files').
   $MANIFEST
   Either the manifest changed or this parser did.  Do not transfer
   167 GiB against a file list nobody agrees on."

  [ "$t" -eq "$EXPECT_FILES" ] || die 3 \
    "the sizes TSV carries $t rows, expected $EXPECT_FILES.
   $SIZES_TSV"

  # -- the two files must describe THE SAME 37, both directions --------
  local miss_tsv="" miss_man="" x
  for x in "${MAN_NAMES[@]}"; do
    [ -n "${MAN_SIZE[$x]:-}" ] || miss_tsv="$miss_tsv $x"
  done
  for x in "${TSV_NAMES[@]}"; do
    [ -n "${MAN_HASH[$x]:-}" ] || miss_man="$miss_man $x"
  done
  [ -z "$miss_tsv" ] || die 3 "hashed in the manifest but ABSENT from the sizes TSV:$miss_tsv"
  [ -z "$miss_man" ] || die 3 "sized in the TSV but NOT HASHED in the manifest:$miss_man"

  # -- and they must AGREE on every size the manifest also states ------
  # An amendment that touched one file and not the other is exactly the
  # drift this catches, and it costs one pass over 37 numbers.
  local bad="" hs
  for x in "${MAN_NAMES[@]}"; do
    hs="${MAN_HSIZE[$x]:-}"
    [ -n "$hs" ] || continue
    [ "$hs" = "${MAN_SIZE[$x]}" ] || bad="$bad $x(manifest=$hs tsv=${MAN_SIZE[$x]})"
  done
  [ -z "$bad" ] || die 3 \
    "the manifest header and the sizes TSV DISAGREE on:$bad
   One of the two was amended and the other was not.  The TSV is the
   authority for the size check, but a disagreement means nobody knows
   which figure is the checkpoint's."

  if [ "$N_HUB" -ne "$EXPECT_HUB" ] || [ "$N_REL" -ne "$EXPECT_REL" ] \
     || [ "$N_XFER" -ne "$EXPECT_XFER" ] || [ "$N_NOHASH" -ne "$EXPECT_NOHASH" ]; then
    say "** the manifest's tier counts have MOVED since this file was written:"
    say "     tier 1 hub               : $N_HUB     (expected $EXPECT_HUB)"
    say "     tier 2 release-manifest  : $N_REL     (expected $EXPECT_REL)"
    say "     tier 3 transfer-only     : $N_XFER     (expected $EXPECT_XFER)"
    say "     UNHASHED                 : $N_NOHASH     (expected $EXPECT_NOHASH)"
    say "   The tiers printed below are the manifest's, not this file's."
    say "   If gx10-2 amended it, update EXPECT_* here and say so."
    say ""
  fi
}

# =====================================================================
# THE URLS AND THE ARITHMETIC
# =====================================================================
url_for() { printf '%s%s' "$SRC_BASE" "$1"; }

check_src_base() {
  case "$SRC_BASE" in
    http://192.168.88.*|https://192.168.88.*)
      die 4 "SRC_BASE points at the ROBOT'S HEAD LINK: $SRC_BASE
   192.168.88.2 is the Pi.  Nothing in this task goes near it." ;;
    http://10.0.0.*|https://10.0.0.*)
      die 4 "SRC_BASE points at the HOUSE LAN: $SRC_BASE
   The transfer path is the point-to-point fabric ${SRC_HOST_REQUIRED},
   which is what gx10-2's serve-payloads.sh binds and the only interface
   it was asked to publish on." ;;
    http://${SRC_HOST_REQUIRED}:*|http://${SRC_HOST_REQUIRED}/*) : ;;
    *)
      die 4 "SRC_BASE is not gx10-2's link address: $SRC_BASE
   Expected http://${SRC_HOST_REQUIRED}:<port>/...
   (results 19:1954-2084; bench/50/gx10-2/serve-payloads.sh)
   If the address really changed, change SRC_HOST_REQUIRED here, in the
   open, and say so in the step line." ;;
  esac
  case "$SRC_BASE" in */) : ;; *) SRC_BASE="$SRC_BASE/" ;; esac
}

manifest_total_bytes() {
  local n t=0
  for n in "${MAN_NAMES[@]}"; do t=$(( t + ${MAN_SIZE[$n]:-0} )); done
  printf '%s' "$t"
}

print_space_math_checkpoint() {
  local total have avail need dev_t dev_d
  total="$(manifest_total_bytes)"
  have="$(dir_bytes "$SNAP_HOST")"
  avail="$(avail_bytes "$SNAP_HOST")"
  local nunsized=0 allow=0 x
  for x in "${MAN_NAMES[@]}"; do [ -n "${MAN_SIZE[$x]:-}" ] || nunsized=$((nunsized+1)); done
  [ "$nunsized" -gt 0 ] && allow="$UNSIZED_ALLOWANCE"
  need=$(( total + allow - have + RESERVE_BYTES ))
  [ "$need" -lt 0 ] && need=0
  dev_t="$(dev_of "$SNAP_HOST")"; dev_d="$(dev_of /var/lib/docker)"
  say "---- FREE-SPACE PRECHECK, RECEIPT ONE (before the first byte) ----"
  say "   target                 $SNAP_HOST"
  say "   sizes from             $SIZES_TSV"
  say "   summed over            ${#TSV_NAMES[@]} of ${#MAN_NAMES[@]} files -- $nunsized unsized"
  say "   TOTAL                  $total  ($(gib "$total"))"
  say "   unsized allowance      $allow  ($(gib "$allow"))  [$([ "$nunsized" -gt 0 ] && echo "for the $nunsized files with no size" || echo 'not needed: every file is sized')]"
  say "   already in target      $have  ($(gib "$have"))   <- resumable at the FILE level"
  say "   reserve, never planned $RESERVE_BYTES  ($(gib "$RESERVE_BYTES"))"
  say "   REQUIRED               $need  ($(gib "$need"))"
  say "   AVAILABLE              $avail  ($(gib "$avail"))"
  say "   margin                 $(( avail - need ))  ($(gib $(( avail - need ))))"
  say "   one pool?              target dev=$dev_t  /var/lib/docker dev=$dev_d  ($([ "$dev_t" = "$dev_d" ] && echo 'SAME filesystem -- receipt two competes with this' || echo 'different filesystems'))"
  [ "$avail" -ge "$need" ] && return 0
  return 1
}

print_space_math_image() {
  local tb adds avail need dev_t
  if [ -n "$TAR_BYTES" ]; then tb="$TAR_BYTES"; else tb="$TAR_BYTES_ASSUMED"; fi
  adds="$LOAD_ADDS_ASSUMED"
  avail="$(avail_bytes "$TAR_DIR")"
  need=$(( tb + adds + RESERVE_BYTES ))
  dev_t="$(dev_of "$TAR_DIR")"
  say "---- FREE-SPACE PRECHECK, RECEIPT TWO (before the first byte) ----"
  say "   tar lands in           $TAR_DIR/$TAR_NAME   (dev=$dev_t)"
  say "   tar size               $tb  ($(gb "$tb"))  [$([ -n "$TAR_BYTES" ] && echo 'stated by gx10-2 via TAR_BYTES' || echo "ASSUMED from A.6's docker images SIZE column")]"
  say "   docker load adds       $adds  ($(gb "$adds"))  [WORST CASE: all 57 layers new]"
  say "                          The brief's ~9.9 GB assumes the 32-layer base is here."
  say "                          IT IS NOT: this box holds qwen38-flash-dgx (61 layers,"
  say "                          20.7 GB), a different lineage.  The real delta is"
  say "                          unknowable until the load prints what it skipped --"
  say "                          which is why that output is saved verbatim below."
  say "   tar kept through load  yes (deleted only after a SUCCESSFUL load)"
  say "   reserve                $RESERVE_BYTES  ($(gib "$RESERVE_BYTES"))"
  say "   REQUIRED               $need  ($(gb "$need"))"
  say "   AVAILABLE              $avail  ($(gb "$avail"))"
  say "   MARGIN                 $(( avail - need ))  ($(gb $(( avail - need ))))"
  [ "$avail" -ge "$need" ] && return 0
  return 1
}

# =====================================================================
# PREFLIGHT.  Reports under DRY_RUN, refuses in a real run.
# =====================================================================
PF_FAILED=0
pf_ok()   { say "  ok      $*"; }
pf_fail() { local c="$1"; shift
  if [ "$DRY" = 1 ]; then say "  FAIL    $*"; PF_FAILED=1; return 0; fi
  die "$c" "$*"
}

engine_state() {
  docker inspect "$ENGINE_NAME" --format '{{.State.Status}}' 2>/dev/null || echo absent
}

symlinks_under() { find "$1" -type l -print -quit 2>/dev/null; }

preflight_common() {
  say "---- PREFLIGHT ($([ "$DRY" = 1 ] && echo 'reported, not enforced' || echo 'enforced')) ----"

  # -- the engine must be down: CLAUDE.md's page-cache rule ---------------
  local st; st="$(engine_state)"
  if [ "$st" = "running" ]; then
    if [ "$ENGINE_MUST_BE_DOWN" = 1 ]; then
      pf_fail 7 "the engine container '$ENGINE_NAME' is RUNNING.
   A bulk write to this NVMe evicts the page cache the n-gram table lives
   in (CLAUDE.md: about 6 % of a 47.68 GiB table is resident, served from
   buff/cache; seven GiB of cache went in 43 s on 2026-09-18).  The window
   is ONE OUTAGE with the engine down through BOTH receipts.
   THIS SCRIPT DOES NOT STOP IT.  Stopping the robot's engine is step 1,
   an announced operator step, not a side effect of a receiver.
   ENGINE_MUST_BE_DOWN=0 overrides, deliberately and out loud."
    else
      say "  !! ENGINE_MUST_BE_DOWN=0 and '$ENGINE_NAME' is RUNNING."
      say "     This will evict the page cache under a live engine.  Said out loud."
    fi
  else
    pf_ok "engine container '$ENGINE_NAME' state: $st"
  fi

  # -- the manifest -------------------------------------------------------
  pf_ok "manifest $MANIFEST"
  pf_ok "  ${#MAN_NAMES[@]} hashed files: $N_HUB hub, $N_REL release-manifest, $N_XFER transfer-only, $N_NOHASH unhashed"
  pf_ok "sizes  $SIZES_TSV   (${#TSV_NAMES[@]} rows; every file sized, so the size check runs on all of them)"

  # -- the link -----------------------------------------------------------
  pf_ok "source base $SRC_BASE"
  pf_ok "  host $SRC_HOST_REQUIRED pinned and enforced; *** PORT $SRC_PORT UNCONFIRMED ***"
  pf_ok "  gx10-2 says it is bound there, but that reached us through a relay"
  pf_ok "  and a port is not marked confirmed on a relay.  The first GET"
  pf_ok "  confirms it or fails cleanly on the first file."

  # -- bench dir ----------------------------------------------------------
  pf_ok "bench dir $BENCH_DIR"
}

preflight_checkpoint() {
  # -- the HF cache -------------------------------------------------------
  if [ -d "$HF_CACHE" ]; then pf_ok "HF cache $HF_CACHE"
  else pf_fail 6 "HF cache missing: $HF_CACHE"; fi

  # -- the snapshot path, and A.3's no-symlinks rule ----------------------
  if [ -L "$SNAP_HOST" ]; then
    pf_fail 5 "the snapshot path ITSELF is a symlink: $SNAP_HOST
   A.3 requires real files at this exact path.  Do not point it elsewhere."
  elif [ -d "$SNAP_HOST" ]; then
    local sl; sl="$(symlinks_under "$SNAP_HOST")"
    if [ -n "$sl" ]; then
      pf_fail 5 "the target contains a SYMLINK: $sl
   A.3 used --local-dir instead of snapshot_download precisely so these
   are REAL FILES -- 'a symlink farm is the wrong thing to serve over a
   link', and it breaks inside the container where blobs/ may not be on
   the same relative path.  Do not fix this by bind-mounting blobs/."
    else
      pf_ok "target has no symlinks: $SNAP_HOST"
    fi
    local nf; nf="$(find "$SNAP_HOST" -maxdepth 1 -type f 2>/dev/null | wc -l)"
    pf_ok "target holds $nf regular file(s) at depth 1 (of ${#MAN_NAMES[@]} expected)"
  else
    pf_fail 6 "target directory does not exist: $SNAP_HOST
   It is created empty by this task's author; recreate it with
     mkdir -p '$SNAP_HOST'
   and nothing else."
  fi

  # -- space --------------------------------------------------------------
  if print_space_math_checkpoint; then
    pf_ok "free space is sufficient for receipt one"
  else
    pf_fail 6 "NOT ENOUGH FREE SPACE for receipt one.  See the arithmetic above.
   Reclaim is a PRE-WINDOW decision, never a mid-window one, and it is
   never 'docker system prune' -- candidates get named and picked one at
   a time.  Both checkpoints and both images stay: that is the way back."
  fi
}

preflight_image() {
  [ -n "$TAR_SHA256" ] || pf_fail 8 \
    "TAR_SHA256 is not set, and this file ships NO DEFAULT.
   gx10-2 supplies the sha256 of the tar it saved.  An invented default
   would be a lie this verifier would then enforce.
     TAR_SHA256=<64 hex from gx10-2> deploy/qwen38-exl3-receive.sh image"
  if [ -n "$TAR_SHA256" ]; then
    case "$TAR_SHA256" in
      [0-9a-f][0-9a-f]*) [ "${#TAR_SHA256}" -eq 64 ] \
          || pf_fail 8 "TAR_SHA256 is ${#TAR_SHA256} characters, expected 64" ;;
      *) pf_fail 8 "TAR_SHA256 is not lowercase hex: $TAR_SHA256" ;;
    esac
  fi
  if print_space_math_image; then
    pf_ok "free space is sufficient for receipt two, worst case"
  else
    pf_fail 9 "NOT ENOUGH FREE SPACE for receipt two.  See the arithmetic above."
  fi
}

# =====================================================================
# VERIFICATION.  The real one.  Read-only.  Runs in BOTH modes.
# =====================================================================
# Per file, in this order, and every line says its tier:
#   present? -> size (when the manifest has one) -> sha256 (when it has one)
# A size mismatch is REPORTED even though the hash then never runs
# (deviation 4).  Returns 0 only if every file passed its strongest
# available check.
VERIFY_MISSING=(); VERIFY_SIZEBAD=(); VERIFY_HASHBAD=(); VERIFY_OK=(); VERIFY_UNHASHED_OK=()

verify_one() {  # <name> ; echoes a verdict word, prints its own line
  local n="$1" f="$SNAP_HOST/$n" tier="${MAN_TIER[$n]:-?}"
  local want_h="${MAN_HASH[$n]:-}" want_s="${MAN_SIZE[$n]:-}"
  local tag; case "$tier" in
    hub)      tag="t1 hub" ;;
    relman)   tag="t2 relman DERIVED" ;;
    transfer) tag="t3 XFER-ONLY" ;;
    UNHASHED) tag="-- UNHASHED" ;;
    *)        tag="?? $tier" ;;
  esac
  if [ ! -f "$f" ]; then
    printf '  MISSING   %-44s  [%s]\n' "$n" "$tag"; VERIFY_MISSING+=("$n"); return 1
  fi
  local have_s; have_s="$(stat -c %s "$f" 2>/dev/null || echo -1)"
  if [ -n "$want_s" ] && [ "$have_s" != "$want_s" ]; then
    printf '  SIZE-BAD  %-44s  [%s]  have %s want %s  (hash not attempted)\n' \
      "$n" "$tag" "$have_s" "$want_s"
    VERIFY_SIZEBAD+=("$n"); return 1
  fi
  if [ -z "$want_h" ]; then
    printf '  NO-HASH   %-44s  [%s]  size %s ok -- CONTENT UNVERIFIED\n' \
      "$n" "$tag" "$have_s"
    VERIFY_UNHASHED_OK+=("$n"); return 0
  fi
  local have_h; have_h="$(sha256sum -- "$f" | cut -d' ' -f1)"
  if [ "$have_h" != "$want_h" ]; then
    printf '  HASH-BAD  %-44s  [%s]  have %s\n' "$n" "$tag" "$have_h"
    printf '            %-44s  %s  want %s\n' "" "" "$want_h"
    VERIFY_HASHBAD+=("$n"); return 1
  fi
  if [ -n "$want_s" ]; then
    printf '  ok        %-44s  [%s]  size+sha256\n' "$n" "$tag"
  else
    printf '  ok        %-44s  [%s]  sha256 only -- NO SIZE IN THE MANIFEST\n' "$n" "$tag"
  fi
  VERIFY_OK+=("$n"); return 0
}

verify_all() {
  VERIFY_MISSING=(); VERIFY_SIZEBAD=(); VERIFY_HASHBAD=(); VERIFY_OK=(); VERIFY_UNHASHED_OK=()
  say "---- VERIFY AGAINST THE COMMITTED SOURCE MANIFEST ----"
  say "     hashes  $MANIFEST"
  say "     sizes   $SIZES_TSV"
  say "     NOT a manifest generated here.  NOT anything gx10-2 sent with"
  say "     the files.  'a truncated file verifies perfectly against a"
  say "     hash of itself' -- the manifest's own header."
  say ""
  say "     THE CHAIN, NOT 'ALL ${#MAN_NAMES[@]} VERIFIED AGAINST THE SOURCE':"
  say "       t1 hub          $N_HUB  the hub's own LFS oid, independent of us"
  say "       t2 relman       $N_REL  from the checkpoint's OWN release-manifest.json,"
  say "                          which agrees with the hub on all 25 files where"
  say "                          both carry a sha256 -- but that file is ITSELF"
  say "                          one of the two we can only transfer-check, so"
  say "                          these ten rest on a source WE RECEIVED"
  say "       t3 XFER-ONLY    $N_XFER  .gitattributes and release-manifest.json:"
  say "                          hashed on gx10-2, the gx10-2->here hop only"
  say "     Sizes: ${#TSV_NAMES[@]} of ${#MAN_NAMES[@]} files carry one, so the size check runs on"
  say "     EVERY file -- it used to run on 30 of 37."
  say ""
  local n
  for n in "${MAN_NAMES[@]}"; do verify_one "$n" || true; done
  say ""
  say "  summary: ${#VERIFY_OK[@]} size+sha256 ok, ${#VERIFY_UNHASHED_OK[@]} size-only (UNVERIFIED content),"
  say "           ${#VERIFY_MISSING[@]} missing, ${#VERIFY_SIZEBAD[@]} wrong size, ${#VERIFY_HASHBAD[@]} wrong hash"
  say "           of ${#MAN_NAMES[@]} files in the manifest."
  [ "${#VERIFY_MISSING[@]}" -eq 0 ] && [ "${#VERIFY_SIZEBAD[@]}" -eq 0 ] \
    && [ "${#VERIFY_HASHBAD[@]}" -eq 0 ]
}

# =====================================================================
# THE HANDSHAKE SENTENCE.  gx10-2 DELETES ITS ONLY COPY ON THIS WORD.
# =====================================================================
print_handshake() {
  local caveat=""
  if [ "${#VERIFY_UNHASHED_OK[@]}" -gt 0 ]; then
    caveat="
  *** AND ${#VERIFY_UNHASHED_OK[@]} FILES (${VERIFY_UNHASHED_OK[*]}) WHICH THE
  COMMITTED MANIFEST CARRIES WITH A SIZE AND NO HASH: their CONTENT IS
  UNVERIFIED and after the delete this box's copy is the only one. ***"
  fi
  cat <<EOT

=====================================================================
THE SENTENCE TO SEND PLANNING.  READ THE LINE ABOVE IT FIRST.
=====================================================================
*** DO NOT SEND THIS UNLESS EVERY FILE VERIFIED. ***  gx10-2 DELETES
    ITS ONLY COPY on this word and only then runs the docker save.  If
    any line above says MISSING, SIZE-BAD or HASH-BAD, this sentence is
    false and sending it destroys the only good copy of the checkpoint.
    The script prints it only on a clean pass; that is not the same as
    a person having read the pass.  Read it.

  checkpoint received on gx10-1: all ${#MAN_NAMES[@]} files of
  wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1 at revision
  ${MODEL_REV} are in place at
  ${SNAP_HOST},
  and every one of the ${#MAN_NAMES[@]} matches BOTH its size in
  ${SIZES_TSV#$REPO_DIR/} AND its sha256 in
  ${MANIFEST#$REPO_DIR/}.
  The chain, stated rather than rounded up to "${#MAN_NAMES[@]} verified against the
  source": ${N_HUB} hashes come from the hub; ${N_REL} come from the checkpoint's own
  release-manifest.json, which agrees with the hub on all ${N_HUB} files where
  both carry one -- but that file is itself one of the ${N_XFER} we can only
  transfer-check (.gitattributes and release-manifest.json), so those ${N_REL}
  rest on a source we RECEIVED; ${N_XFER} are transfer checks alone.${caveat}
  gx10-2 may delete its copy and run the docker save.

=====================================================================
EOT
}

# =====================================================================
# RECEIPT ONE
# =====================================================================
fetch_one() {  # <name>
  local n="$1" u f part t0 t1 sz
  u="$(url_for "$n")"; f="$SNAP_HOST/$n"; part="$f.part"
  # DEVIATION 3: NEVER RESUME.  Whatever is there is wrong; start clean.
  rm -f -- "$part"
  [ -e "$f" ] && { say "     removing the existing (unverified) file before a WHOLE refetch"; rm -f -- "$f"; }
  say "     GET $u"
  t0=$SECONDS
  curl "${CURL_OPTS_BASE[@]}" -o "$part" -- "$u" || {
    rm -f -- "$part"
    die 20 "fetch failed: $u
   Nothing partial was kept.  Check gx10-2 is serving $SRC_BASE (the PORT
   is the value this file could not establish) and run this again -- it
   is idempotent at the file level and will skip everything verified."
  }
  t1=$SECONDS
  sz="$(stat -c %s "$part" 2>/dev/null || echo 0)"
  say "     $sz bytes in $(( t1 - t0 ))s$( [ $(( t1 - t0 )) -gt 0 ] && awk -v b="$sz" -v s="$(( t1 - t0 ))" 'BEGIN{printf "  (%.1f MB/s)", b/s/1000000}' )"
  mv -f -- "$part" "$f"
}

receipt_one() {
  say ""
  say "====================================================================="
  say "RECEIPT ONE -- the 37-file checkpoint, SERIALLY, over the link"
  say "====================================================================="
  say "  from   $SRC_BASE"
  say "  into   $SNAP_HOST"
  say "  serial by design: the link carries the robot's STT (:18801) and"
  say "  TTS (:8013) on gx10-2, a parallel fetch buys little on one stream,"
  say "  and a partial state with N in flight has N answers."
  say ""

  preflight_common
  preflight_checkpoint
  say ""

  say "---- EVERY URL AND EVERY PATH ----"
  say "   every file below lands in   $SNAP_HOST/<name>"
  say "   hub      = the hub's own LFS oid, independent of us"
  say "   relman   = the checkpoint's own release-manifest.json, hub-corroborated"
  say "              on all $N_HUB files where both carry one -- but that file is"
  say "              itself transfer-only, so these rest on a source WE RECEIVED"
  say "   transfer = hashed on gx10-2; the gx10-2->here hop only"
  say "   every size below is A3-checkpoint-SIZES.tsv's, and all ${#MAN_NAMES[@]} have one"
  local n
  for n in "${MAN_NAMES[@]}"; do
    printf '  %-9s %18s B  %s\n' "${MAN_TIER[$n]:-?}" "${MAN_SIZE[$n]:--}" "$(url_for "$n")"
  done
  say ""

  if [ "$DRY" = 1 ]; then
    say "---- WHAT THE REAL RUN WOULD DO, PER FILE ----"
    say "   1. skip it if it is already present AND verifies against the"
    say "      committed source manifest (size, then sha256) -- printed as"
    say "      a line saying so;"
    say "   2. otherwise rm the existing file and any .part, then GET the"
    say "      WHOLE file to <name>.part -- NEVER a resume, no curl -C -;"
    say "   3. verify the .part: size first, then sha256, tier named;"
    say "   4. mv into place only on a pass, so a partial never holds the"
    say "      final name;"
    say "   5. refuse the handshake sentence unless every file passed."
    say ""
    say "---- FETCHING NOTHING.  Verifying what is on disk RIGHT NOW. ----"
    say ""
  fi

  if [ "$DRY" != 1 ]; then
    # ---- the fetch, serial, with a verify after each file --------------
    local i=0 total="${#MAN_NAMES[@]}"
    for n in "${MAN_NAMES[@]}"; do
      i=$((i+1))
      printf '[%2d/%2d] %s  [%s]\n' "$i" "$total" "$n" "${MAN_TIER[$n]:-?}"
      if [ -f "$SNAP_HOST/$n" ]; then
        # idempotent at the FILE level: a verified file is skipped, loudly
        if verify_one "$n" >/dev/null 2>&1; then
          printf '     SKIP -- already present and verifies against the source manifest\n'
          continue
        fi
        printf '     present but does NOT verify -- deleting and refetching WHOLE\n'
      fi
      fetch_one "$n"
    done
    say ""
    # A.3's symlink rule again, AFTER the fetch: nothing we did may have
    # created one, and this is cheap next to being wrong.
    local sl; sl="$(symlinks_under "$SNAP_HOST")"
    [ -z "$sl" ] || die 5 "a SYMLINK appeared under the target after the fetch: $sl"
  fi

  local rc=0
  verify_all || rc=1

  # A.3's file count, said as its own line so a reader sees it.
  local nf; nf="$(find "$SNAP_HOST" -maxdepth 1 -type f 2>/dev/null | wc -l)"
  say "  files at depth 1 in the target: $nf   (A.3: 37)"
  local extra
  extra="$(cd "$SNAP_HOST" 2>/dev/null && ls -A 2>/dev/null | grep -v -F -x -f <(printf '%s\n' "${MAN_NAMES[@]}") || true)"
  if [ -n "$extra" ]; then
    say "  entries present that the manifest does NOT list (reported, not fatal):"
    printf '    %s\n' $extra
  fi
  say ""

  if [ "$rc" -ne 0 ]; then
    say "!! CHECKPOINT NOT VERIFIED."
    say "   THE HANDSHAKE SENTENCE IS NOT PRINTED AND MUST NOT BE SENT."
    say "   gx10-2 still holds the only good copy and must keep it."
    if [ "$DRY" = 1 ]; then
      say ""
      say "   Under DRY_RUN=1 this is a READ of what is on disk right now,"
      say "   and nothing was fetched to change it.  Before the window, with"
      say "   the target directory empty, 37 MISSING and this exit code are"
      say "   the CORRECT answer, and seeing them is the point: the failure"
      say "   path ran, the count is the manifest's own, and the exit is"
      say "   non-zero.  A check that has never said no is not a check."
    fi
    exit 20
  fi

  if [ "${#VERIFY_UNHASHED_OK[@]}" -gt 0 ] && [ "$ACCEPT_UNHASHED" != 1 ]; then
    say "!! ${#VERIFY_UNHASHED_OK[@]} FILE(S) HAVE NO HASH IN THE COMMITTED MANIFEST:"
    printf '     %s\n' "${VERIFY_UNHASHED_OK[@]}"
    say "   Their size matches and their CONTENT IS UNVERIFIED.  The manifest"
    say "   carries them as 'MISSING LOCALLY, cannot hash' -- they were not in"
    say "   gx10-2's copy when it was written."
    say ""
    say "   THE HANDSHAKE SENTENCE IS REFUSED, because gx10-2 deletes its only"
    say "   copy on that word and five files would then exist nowhere with a"
    say "   checked hash."
    say ""
    say "   THE REMEDY IS CHEAP AND IS THE RIGHT ONE: those files total"
    say "   6,749,330 B, they exist on gx10-2 now, and gx10-2 amends the"
    say "   committed manifest with their sha256 before the window.  Then this"
    say "   script verifies all 37 and prints the sentence on its own."
    say ""
    say "   ACCEPT_UNHASHED=1 overrides.  It is a judgement about risk, not a"
    say "   formality, and the sentence then carries the caveat in its text."
    exit 23
  fi

  # A SILENT GUARD AND AN ABSENT GUARD LOOK IDENTICAL.  Say which this is.
  if [ "${#VERIFY_UNHASHED_OK[@]}" -eq 0 ]; then
    say "---- THE UNHASHED REFUSAL (exit 23) DID NOT FIRE, AND WHY ----"
    say "   0 of ${#MAN_NAMES[@]} files are unhashed, so there was nothing for it to"
    say "   refuse.  It is NOT gone and it was NOT removed: when this file"
    say "   was written the committed manifest carried five files as"
    say "   'MISSING LOCALLY, cannot hash' and this run would have exited 23."
    say "   gx10-2 amended the manifest and those five now carry tier-2"
    say "   hashes.  The count is read from the manifest at run time, so a"
    say "   manifest that regresses brings the refusal straight back."
    say "   It was driven against a manifest that needed it before this"
    say "   file was published -- see WHAT WAS EXERCISED in the header."
    say ""
  fi

  print_handshake
}

# =====================================================================
# RECEIPT TWO
# =====================================================================
receipt_two() {
  say ""
  say "====================================================================="
  say "RECEIPT TWO -- the image tar: fetch, verify, load, record, delete"
  say "====================================================================="
  say "  This runs ONLY AFTER the handshake: gx10-2 has deleted its copy of"
  say "  the checkpoint and run the docker save.  The engine stays down"
  say "  through it -- bringing the old engine up while waiting costs a"
  say "  second weight reload and puts the robot on an engine we are about"
  say "  to take away again."
  say ""

  preflight_common
  preflight_image
  say ""

  local u="${SRC_BASE}${TAR_NAME}" f="$TAR_DIR/$TAR_NAME"
  say "---- THE URL AND THE PATH ----"
  say "   GET  $u"
  say "   ->   $f"
  say "   expected sha256  ${TAR_SHA256:-<REQUIRED, no default -- gx10-2 supplies it>}"
  say "   image expected   $IMAGE_TAG_EXPECTED"
  say "                    $IMAGE_ID_EXPECTED   (A.6, 57 layers, base 32, +25)"
  say ""

  if [ "$DRY" = 1 ]; then
    say "---- WHAT THE REAL RUN WOULD DO ----"
    say "   1. mkdir -p $TAR_DIR"
    say "   2. rm any stale .part, GET the WHOLE tar -- never a resume;"
    say "   3. sha256sum it and compare against TAR_SHA256 -- REFUSE on a"
    say "      mismatch and KEEP the tar, so it can be looked at;"
    say "   4. docker load -i <tar>, saving its output VERBATIM to"
    say "      $BENCH_DIR/B2-docker-load-<ts>.txt"
    say "      and counting the layers it says it already had -- THAT is"
    say "      how we learn the real layer delta on this box;"
    say "   5. read back the loaded image's id and layer count (read-only)"
    say "      and compare against A.6's $IMAGE_ID_EXPECTED;"
    say "   6. DELETE THE TAR, and only the tar."
    say "   *** NO docker rmi.  BOTH IMAGES STAY. ***  The old engine's"
    say "   image is the way back and this file never touches it."
    say ""
    say "---- FETCHING NOTHING, LOADING NOTHING. ----"
    local st; st="$(docker image inspect "$IMAGE_TAG_EXPECTED" --format '{{.Id}}' 2>/dev/null || true)"
    if [ -n "$st" ]; then say "   (the image is ALREADY on this box: $st)"
    else say "   (the image is not on this box yet, which is expected before the window)"; fi
    say ""
    say "   NOTE ON THE MARGIN ABOVE, DRY-RUN ONLY: receipt one has not"
    say "   landed, so AVAILABLE is about 167 GiB higher tonight than it"
    say "   will be when this really runs.  In the window the same"
    say "   arithmetic is printed against the true figure and REFUSES on"
    say "   its own; do not read tonight's margin as the window's."
    if [ "$PF_FAILED" = 1 ]; then
      say ""
      say "!! at least one preflight check would REFUSE right now."
      say "   Before the window that is the CORRECT answer -- the engine is"
      say "   up (it must be down for the real run) and gx10-2 has not"
      say "   supplied TAR_SHA256 because it has not run the docker save."
      say "   Exiting NON-ZERO so the refusal is seen, not skimmed."
      return 24
    fi
    return 0
  fi

  mkdir -p "$TAR_DIR" "$BENCH_DIR"
  rm -f -- "$f.part"
  [ -e "$f" ] && { say ">> removing an existing tar before a WHOLE refetch (never a resume)"; rm -f -- "$f"; }
  say ">> fetching the tar"
  local t0=$SECONDS
  curl "${CURL_OPTS_BASE[@]}" -o "$f.part" -- "$u" || {
    rm -f -- "$f.part"; die 21 "fetch failed: $u  (nothing partial kept)"
  }
  mv -f -- "$f.part" "$f"
  local sz; sz="$(stat -c %s "$f")"
  say ">> $sz bytes ($(gb "$sz")) in $(( SECONDS - t0 ))s"

  say ">> verifying sha256 against the value gx10-2 supplied"
  local have; have="$(sha256sum -- "$f" | cut -d' ' -f1)"
  if [ "$have" != "$TAR_SHA256" ]; then
    say "   have $have"
    say "   want $TAR_SHA256"
    die 21 "TAR SHA256 MISMATCH.  The tar is KEPT at $f so it can be looked at.
   NOTHING WAS LOADED.  Do not load it, do not resume it: refetch it whole."
  fi
  say "   ok  $have"

  local LOADLOG="$BENCH_DIR/B2-docker-load-$TS.txt"
  say ">> docker load -i $f"
  say "   its output is the record; the counts below are a convenience."
  {
    echo "# docker load, task 55 receipt two, $(date -u +%FT%TZ) on $(hostname)"
    echo "# tar $f  $sz B  sha256 $have"
    echo "# docker $(docker --version 2>/dev/null)"
    echo "#"
  } > "$LOADLOG"
  # \r-stripped and de-duplicated so a progress bar cannot fill bench/
  # (CLAUDE.md: nothing over 5 MB under bench/).
  #
  # `set +e` around the pipeline ON PURPOSE.  With `set -e` and
  # `set -o pipefail` a failing `docker load` kills the script AT the
  # pipeline, so the PIPESTATUS read and the message naming the kept tar
  # and the saved log would never run -- the failure path would be the
  # one piece of this that printed nothing.  results 28 lost a failing
  # container's log to exactly that kind of hurry.
  local lrc
  set +e
  docker load -i "$f" 2>&1 | tr '\r' '\n' | awk 'NF && !seen[$0]++' | tee -a "$LOADLOG"
  lrc="${PIPESTATUS[0]}"
  set -e
  [ "$lrc" -eq 0 ] || die 22 "docker load failed (exit $lrc).  The tar is KEPT at $f.
   Its output is at $LOADLOG, and the image was NOT removed or altered."

  say ""
  say "---- WHAT docker load REPORTED IT SKIPPED ----"
  say "   This is the only way to learn the real layer delta on this box;"
  say "   the brief's ~9.9 GB assumed a base that is NOT here (see header)."
  local already loading
  already="$(grep -c -i 'already exists' "$LOADLOG" || true)"
  loading="$(grep -c -i 'loading layer' "$LOADLOG" || true)"
  say "   layers reported already present : ${already:-0}"
  say "   layers reported loaded          : ${loading:-0}"
  say "   A.6 says the image has 57 layers, 32 of them the base."
  say "   *** The exact wording is docker 29.2.1's and was NOT verified when"
  say "       this file was written.  If these counts look wrong, READ"
  say "       $LOADLOG -- the file is the record, the counts are not."
  say ""

  say "---- THE IMAGE, READ BACK (read-only) ----"
  local id nl
  id="$(docker image inspect "$IMAGE_TAG_EXPECTED" --format '{{.Id}}' 2>/dev/null || true)"
  nl="$(docker image inspect "$IMAGE_TAG_EXPECTED" --format '{{len .RootFS.Layers}}' 2>/dev/null || true)"
  say "   $IMAGE_TAG_EXPECTED  id=${id:-<not found>}  layers=${nl:-?}"
  if [ -n "$id" ] && [ "$id" != "$IMAGE_ID_EXPECTED" ]; then
    say "   ** THE ID IS NOT A.6's **"
    say "      A.6      $IMAGE_ID_EXPECTED"
    say "      loaded   $id"
    say "      A.6's image was built on gx10-2 at recipe HEAD 847f45b.  A"
    say "      different id means a different build.  Do NOT pass it to the"
    say "      recreate without saying so: that script requires"
    say "      IMAGE_ID_EXPECTED and enforces it, which is the point."
  fi
  say ""

  say ">> deleting the tar (and ONLY the tar)"
  rm -f -- "$f"
  say "   removed $f"
  say "   free now: $(gb "$(avail_bytes "$TAR_DIR")")"
  say ""
  cat <<EOT
---- NEXT, AND IT IS NOT THIS FILE ----
  deploy/qwen38-exl3-recreate.sh is already written.  Dry-run it, then
  run it, with the id READ ABOVE:

    IMAGE=$IMAGE_TAG_EXPECTED \\
    IMAGE_ID_EXPECTED=${id:-<from docker images --no-trunc>} \\
      deploy/qwen38-exl3-recreate.sh

  *** NO docker rmi.  BOTH IMAGES AND BOTH CHECKPOINTS STAY ON DISK
      UNTIL RYAN HAS JUDGED. ***  That is the way back's margin.
EOT
}

# =====================================================================
# DISPATCH
# =====================================================================
usage() {
  cat <<EOT
task 55 receiver -- the two receipts of the swap window, on gx10-1.

  deploy/qwen38-exl3-receive.sh checkpoint     receipt one
  deploy/qwen38-exl3-receive.sh image          receipt two (needs TAR_SHA256)
  DRY_RUN=1 deploy/qwen38-exl3-receive.sh both dry run of both, in order

  DRY_RUN=1   fetches nothing, loads nothing, deletes nothing.  It prints
              every URL, every path, every check and the free-space
              arithmetic, AND RUNS THE REAL VERIFICATION read-only.
              *** IT EXITS NON-ZERO WHEN THAT VERIFICATION FAILS. ***
              Against tonight's empty target it must report 37 missing
              files and exit 20.  That is the point of dry-running it.
              'image' under DRY_RUN exits 24 while any preflight check
              would refuse -- tonight, the engine being up and gx10-2
              not yet having supplied TAR_SHA256.  Both are correct
              before the window.

exit codes
   2 usage / 'both' outside a dry run      7 the engine is still running
   3 the manifest is unreadable or has     8 TAR_SHA256 missing or malformed
     drifted from 37 files                 9 not enough space for receipt two
   4 SRC_BASE is not gx10-2's link        20 checkpoint NOT verified  <- the
   5 a symlink in the target (A.3)           dry run's expected failure
   6 not enough space / target absent     21 tar sha mismatch or fetch failed
  23 files with no hash in the manifest   22 docker load failed
     -- the handshake is REFUSED          24 dry run: a preflight would refuse

  'both' is refused in a real run: the step between the two receipts is a
  BLOCKING HUMAN HANDSHAKE -- gx10-2 deletes its only copy of the
  checkpoint on our word and only then runs the docker save.  A script
  must not hold that step inside itself.

  This file does NOT stop the engine and does NOT run the recreate.
  The recreate is deploy/qwen38-exl3-recreate.sh and already exists.

environment
  SRC_PORT=$SRC_PORT            *** A GUESS.  Confirm with gx10-2. ***
  SRC_BASE=$SRC_BASE
  HF_CACHE=$HF_CACHE
  TAR_SHA256                    REQUIRED for 'image'.  No default, ever.
  TAR_BYTES                     optional; gx10-2's stated tar size
  ACCEPT_UNHASHED=0             1 to accept the 5 unhashed tier-3 files
  ENGINE_MUST_BE_DOWN=1         0 to override, loudly
  RESERVE_BYTES=$RESERVE_BYTES
EOT
}

MODE="${1:-}"
case "$MODE" in
  checkpoint|image|both) : ;;
  ""|-h|--help|help) usage; exit 2 ;;
  *) usage; die 2 "unknown subcommand: $MODE" ;;
esac
if [ "$MODE" = both ] && [ "$DRY" != 1 ]; then
  die 2 "'both' is only accepted under DRY_RUN=1.
   The two receipts are separated by a BLOCKING HANDSHAKE: gx10-2 deletes
   its only copy of the checkpoint on our word and only then runs the
   docker save.  Run 'checkpoint', send the sentence it prints once a
   person has read the pass, then run 'image'."
fi

say "====================================================================="
say "task 55 receiver -- $(date -u +%FT%TZ) on $(hostname)"
say "mode: $MODE   DRY_RUN=$DRY"
[ "$DRY" = 1 ] && say "*** DRY RUN: nothing is fetched, loaded, moved or deleted. ***"
say "====================================================================="

check_src_base
parse_manifest
assert_manifest

case "$MODE" in
  checkpoint) receipt_one ;;
  image)      receipt_two ;;
  both)
    RC1=0; RC2=0
    # SUBSHELLS, deliberately: receipt_one ends in `exit 20` on a failed
    # verification, and an `exit` inside a function ends the whole script.
    # Without these, `both` would stop at receipt one's refusal and receipt
    # two's dry run -- the half a reader most needs to see before the
    # window -- would never print.  Found by RUNNING it, not by reading.
    ( receipt_one ) || RC1=$?
    say ""
    say "---------------------------------------------------------------"
    say "(dry run only) receipt one would be followed by the BLOCKING"
    say "handshake before receipt two.  Showing receipt two's dry run now"
    say "so both are on one screen; IN A REAL WINDOW THEY ARE TWO RUNS,"
    say "with a person's word in between."
    say "---------------------------------------------------------------"
    ( receipt_two ) || RC2=$?
    say ""
    say "---- BOTH RECEIPTS, DRY: receipt one exit $RC1, receipt two exit $RC2 ----"
    [ "$RC1" -ne 0 ] && exit "$RC1"
    exit "$RC2"
    ;;
esac
