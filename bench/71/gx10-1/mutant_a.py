import sys
p=sys.argv[1]+'/brain/src/brain/gateway_voice/session.py'
s=open(p).read()
old='''        if self._pcm is not None:
            while not self._pcm.empty():
                with contextlib.suppress(asyncio.QueueEmpty):
                    self._pcm.get_nowait()
        self._pcm_pending = 0'''
assert old in s
s=s.replace(old,'''        if True:  # MUTANT A: the cancel does NOT drain the hold.
            return
        self._pcm_pending = 0''',1)
open(p,'w').write(s); print('mutant A: _drain_pcm is a no-op')
