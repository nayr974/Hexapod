import pathlib
DOC = '''
#: TASK 106 PART D.4. The RUNTIME pause's two ledger events, one per EDGE and
#: never per tick. `PERCEPTION_SEV` exists and is a START-TIME switch, so
#: using it costs a perception restart -- which resets every SEV counter, the
#: instrument a bench window is measured with, rebuilds the gallery and the
#: persons bookkeeping, and blinds the robot. These rows are the record that
#: a window was quiet DELIBERATELY: without them a reader differencing
#: `described` across a bench window cannot tell a pause from a dead
#: detector, which is `sev-detector.md` 15.9's silent death wearing a new
#: hat. `sev_paused` carries why and until when; `sev_resumed` carries how
#: long the pause lasted and how many ticks it swallowed.
SEV_PAUSED = "sev_paused"
SEV_RESUMED = "sev_resumed"
'''
for rel in ("perception/src/perception/row_keys.py", "brain/src/brain/row_keys.py"):
    p = pathlib.Path(rel); src = p.read_text()
    a = 'SEV_CALL = "sev_call"\n'
    assert src.count(a) == 1, rel
    src = src.replace(a, a + DOC, 1)
    e = "    SEV_HELD, SEV_ABORTED, SEV_CALL,\n})"
    assert src.count(e) == 1, rel
    src = src.replace(e, "    SEV_HELD, SEV_ABORTED, SEV_CALL, SEV_PAUSED, SEV_RESUMED,\n})", 1)
    al = '    "SEV_CALL",\n'
    assert src.count(al) == 1, rel
    src = src.replace(al, al.replace("SEV_CALL", "SEV_PAUSED") + al.replace("SEV_CALL", "SEV_RESUMED") + al, 1)
    p.write_text(src); print("ok", rel)
