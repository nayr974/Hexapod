The gaze journal and its three frozen views — 2026-09-16, task 39 Part G

bench/39/gx10-1/partG/gaze.jsonl is THE CANONICAL FILE, 10,404 lines,
armed 01:04:32.878Z and disarmed 01:29:05.334Z.
  sha256 4eb9070da25cb0a5a8f5c094f6007dc3b69e22454295f46193cefa202656155b

The three freezes taken during the windows were each a BYTE-EXACT PREFIX of it,
verified with cmp before they were removed. They are NOT kept as files: four
copies of one stream is 11.6 MB of 95%-redundant data, and bench/ keeps the
derived tables and the scripts that produced them. Reconstruct any of them
deterministically:

  gaze-window.jsonl                  head -n  7365 partG/gaze.jsonl   # first 'done', WITHOUT the extra leg
  gaze-window-final.jsonl            head -n 10170 partG/gaze.jsonl   # Ryan's second 'done', WITH the extra leg
  dryrun-gaze-snapshot-0129Z         head -n 10404 partG/gaze.jsonl   # == the whole file

THE TABLE IN RESULTS 39 F.3 WAS COMPUTED FROM THE 10,170-LINE PREFIX,
--since 2026-09-16T01:14:35Z --until 2026-09-16T01:28:34.132Z.

Why this file exists: results 38 shipped gaze.jsonl beside gaze-final.jsonl,
two names three lines apart, and it cost task 39 a read to discover that
'final' was the EARLIER of the two and that both produced identical tables.
A prefix recorded as a line count cannot develop that ambiguity.
