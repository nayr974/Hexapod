"""Task 71 negative control C: only `_drop` guards a held frame.

Removes, from a copy of the tree, every cancel-epoch check on the lookahead
path (the per-record one in `_send_clause`, the per-clause `live`, the
per-frame one in `_send_frames`) and the hold's drain, leaving `_drop` alone.
`_begin_audio` clears `_drop` for the next reply, so the cancelled reply's
held clause then plays underneath it. Run against
`tests/rules/test_clause_lookahead.py`.
"""
import sys
p = sys.argv[1] + '/brain/src/brain/gateway_voice/session.py'
s = open(p).read()
subs = [
 ("""            if not live or rec.epoch != self._cancel_epoch or self.closed:
                continue""",
  """            if not live or self.closed:  # MUTANT C: no epoch on a held record
                continue"""),
 ("""        live = epoch == self._cancel_epoch and not self.closed""",
  """        live = not self.closed  # MUTANT C: no epoch on a held clause"""),
 ("""        if epoch is not None and epoch != self._cancel_epoch:
            return
        size = self.tts_engine.sample_rate * 2 * protocol.TTS_FRAME_MS // 1000""",
  """        size = self.tts_engine.sample_rate * 2 * protocol.TTS_FRAME_MS // 1000"""),
 ("""            if self._drop or self.closed:
                return
            if epoch is not None and epoch != self._cancel_epoch:
                return""",
  """            if self._drop or self.closed:
                return"""),
 ("""        if self._pcm is not None:
            while not self._pcm.empty():
                with contextlib.suppress(asyncio.QueueEmpty):
                    self._pcm.get_nowait()
        self._pcm_pending = 0""",
  """        if True:  # MUTANT C: the hold is not drained
            return
        self._pcm_pending = 0"""),
]
for a, b in subs:
    assert a in s, a[:60]
    s = s.replace(a, b, 1)
open(p, 'w').write(s)
print('mutant C: only _drop guards a held frame')
