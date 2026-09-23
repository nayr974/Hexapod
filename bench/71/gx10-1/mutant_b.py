import sys
p=sys.argv[1]+'/brain/src/brain/gateway_voice/session.py'
s=open(p).read()
# the sender stops checking the epoch on a held record, and _send_frames stops too
a='''            if not live or rec.epoch != self._cancel_epoch or self.closed:
                continue'''
assert a in s
s=s.replace(a,'''            if not live or self.closed:  # MUTANT B: no epoch check on a held record
                continue''',1)
b='''        if epoch is not None and epoch != self._cancel_epoch:
            return
        size = self.tts_engine.sample_rate * 2 * protocol.TTS_FRAME_MS // 1000'''
assert b in s
s=s.replace(b,'''        size = self.tts_engine.sample_rate * 2 * protocol.TTS_FRAME_MS // 1000''',1)
c='''            if self._drop or self.closed:
                return
            if epoch is not None and epoch != self._cancel_epoch:
                return'''
assert c in s
s=s.replace(c,'''            if self.closed:  # MUTANT B: neither _drop nor the epoch stops a frame
                return''',1)
# and the drain, so the held records actually reach the sender
d='''        if self._pcm is not None:
            while not self._pcm.empty():
                with contextlib.suppress(asyncio.QueueEmpty):
                    self._pcm.get_nowait()
        self._pcm_pending = 0'''
assert d in s
s=s.replace(d,'''        if True:  # MUTANT B: and the hold is not drained either
            return
        self._pcm_pending = 0''',1)
open(p,'w').write(s); print('mutant B: held frames carry no cancel epoch')
