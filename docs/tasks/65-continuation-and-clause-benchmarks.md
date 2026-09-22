# Task 65: remaining pre-MTP speech-path benchmarks

Ryan authorized continuing through the items before MTP on 2026-09-22, with
reduced coordination and usage. Owner GX2: offline authoring on gx10-2, Sol
medium. GX1 later owns real-model execution after one package review and a
planning-announced producer hold. Do not build or enable MTP in this task.
Results `docs/results/65-continuation-and-clause-benchmarks.md`; artifacts
`bench/65/gx10-2/`, with GX1 results later in its own subdirectory.

## Bounded autonomous preparation

Use Task64's identified missing seams to implement one private lifecycle
adapter over actual RunEngine/PacingConfig/SpeechProgressRegistry and the
production cutter. Reuse Task61/63/64 fixture, gateway transport, durable public
body capture, quality checks, simulated playback and supervisor mechanisms.
No replacement pacing algorithm or production edits. Work for at most30minutes
and two correction cycles. Return READY or an exact BLOCKED record rather than
expand architecture indefinitely. Communicate completion or a material blocker
directly to Windows task01a0c773-ad6d-7c13-a4f1-364737bd3783, host local.
No child agents, per-step questions, repeated status polling or extra experiments.

## Frozen comparisons

1. Continuous generation versus production first-clause abort/hold/continuation.
   Preserve full public bootstrap/history, model, decoding, tools and output
   budget. Inject deterministic playback events through actual SpeechProgress
   and speaker-flush callbacks. First qualify short answers ending in request1,
   multi-clause continuation, cancellation during each phase, mocked tool
   boundary, and terminal delivery after playback finishes. Never call real
   tools, robot sessions, Pi, STT/TTS or another box. Report simulated playback
   explicitly; these cannot establish acoustic quality or first-heard latency.
2. First-clause release: read actual cutter configuration and extract baseline
   behavior from the same saved token streams. Replay one prospectively fixed
   modest threshold candidate through the real cutter, without new generation
   calls. Include punctuation, abbreviations, numbers, short replies and tool
   preambles. Record release time/text, completion boundaries and subsequent
   simulated gaps. Reject broken phrases and longer gaps. Acoustic/prosody
   quality remains untested; no production threshold change follows this replay.
3. Prefix stability: audit actual saved request bodies by session/arm, compare
   first differing text positions and stable-prefix hashes, and identify intended
   continuation/history/nonce changes. Token positions require the real tokenizer,
   never characters-divided-by-four. Preserve useful context; propose rather
   than deploy any reordering.

Freeze fixtures and oracles before live execution. Pin temperature0 identically
at supported benchmark-only request seams. Use at least two fixed conversation
profiles (short and multi-clause), three balanced pairs each, with common full
context and a stated identical simulated playback policy. Preserve total useful
output budget across modes; measure discarded generation and extra prefill.
Quality includes required recalled facts, instruction following, nonduplication,
continuation coherence, and correct terminal/tool state. Retain raw outputs for
blinded review; mocks cannot establish model quality or performance.

## Deliverable and live boundary

Provide one manifest, actual owner-specific supervisor argv dry run, one complete
offline preparation-to-report command, pinned source/dependency hashes and
machine-readable report. Exercise the exact live entry with mocked transport,
one intentionally failed quality arm, all remaining predeclared arms and final
cleanup. Validate and save every full public request BEFORE forwarding, including
failures. Reuse cancellation/SSE/deadline/request-cap controls, not a new suite.
Report failures/exclusions separately; never convert a failed case into a pass.

Proposed GX1 execution ceiling:120generationPOSTs,32tokenizerPOSTs,15measured
minutes,60second whole-request deadlines. Derive worst-case totals from real
warm passes, continuations and failures. If the schedule exceeds the ceiling,
reduce fixed repeats prospectively or deliver a smaller declared schedule; no
live adaptive retries. At most one foreground plus one background. Critical
execution uses reviewed independent systemd user SERVICE, direct venv, exact
testedHEAD/clean productiontree includinguntracked/stoppedwriters, currentmodel/
boot/quiet gates, unit install/no-op and effective settings, bounded children,
per-second memory/health trace, independent ExecStopPost restoring all original
producers. Stop on engineerror, bootchange, productiononset/activity or available
memory<4GiB OR(free<2.5GiB ANDavailable<11GiB). No engineboot or watchdogchange.
GX2 preparation authorizes NO live requests. Final review selects whether this
package is ready for one announced GX1 window; no user interaction is required.

## Constraints and publication

OwnGX2 only; no cross-boxSSH/mutations, live robot sessions, Pi speech/motion,
STT/TTS/TierB requests or changes, external tools, production onset/store,
dockerexec, service/restart/dependency/system/security/driver/power changes,
bulkdownloads, model/cachedeletion, thirdpartycloneedits or secrets. Existingvenv,
bounded offlinechecks with512MiB limit and single-threadBLAS, no fullsuite.
Tmpfs for sizeable scratch; small publictext underbench, noartifact>5MiB. Stop
processes byknownPID/unit, never patterns. No criticalwork in harnessbackground
tasks; detachedcriticaljobs require independent systemduserSERVICE/cgroup and
logs/ceiling. Read scratchdu atcloseout. Preserve unrelatedfiles.

StandingHexapodcommitpush authorization applies: explicitstaging, reviewedstaged
diff, safeFF only; no softreset/restack/forcepush/branch/PR. GX1 currently owns
publication for Task64. Prepare own disjointfiles, then report READY_FOR_PUBLISH;
Windows releases publication after GX1 completes. Never delete an incoming
brief while synchronizing. Record all commands, versions,UTC, fixture/source
hashes, positive/negativecontrols and limitations in results. No production
optimization is selected until real measurements and quality have been reviewed.
