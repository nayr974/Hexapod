"""880: counts only (no text, no audio) from pop2.json -> stdout JSON."""
import json, collections as C
rows = json.load(open('pop2.json'))
SONG = {'20261206T171452.445Z', '20261206T171500.2', '20261206T171509.5', '20261206T171517.4', '20261206T171543.3', '20261206T171559.5'}
def bucket(s): return '<2s' if s < 2 else ('2-4s' if s <= 4 else '>4s')
def kind(r):
    if r['cls'] == 'HIS': return 'HIS (voice, bound to his face 450ed9, n_present 1)'
    if any(r['file'].startswith(p) for p in SONG): return 'media: song lyrics in scrobble window'
    if r.get('stt') == 'second_pass_no_speech': return 'no speech (second_pass_no_speech)'
    if r.get('stt') == 'second_pass_error' and not r.get('text', '').strip(): return 'no text (second_pass_error)'
    if r['cls'] == 'nojoin': return 'not joined to a turn row'
    if r['echo']: return 'robot echo candidate (text >=80% words of a reply <60 s before)'
    if r.get('n_present') == 0: return f"unknown: {r['source']}, n_present 0, binding {r.get('bound_by')}"
    if r.get('bound_by') == 'face': return f"his face, {r['source']} (n_present {r.get('n_present')})"
    return f"unbound/standing: {r['source']}, n_present {r.get('n_present')}, binding {r.get('bound_by')}"
out = {'clips': len(rows), 'first': rows[0]['file'][:20], 'last': rows[-1]['file'][:20],
       'kinds': dict(C.Counter(kind(r) for r in rows).most_common()),
       'HIS_by_length': dict(C.Counter(bucket(r['dur']) for r in rows if r['cls'] == 'HIS')),
       'other_face_bound': sum(1 for r in rows if r.get('bound_by') == 'face' and r.get('face_id') != '450ed9'),
       'face_ids_bound': sorted({r.get('face_id') for r in rows if r.get('bound_by') == 'face'}),
       'before_0310_game_stretch': sum(1 for r in rows if r['file'] < '20261206T031000'),
       'tail_0310_0315_unbound_voice': sum(1 for r in rows if '20261206T031000' <= r['file'] < '20261206T031500' and r['cls'] != 'HIS'),
       'tail_0310_0315_HIS': sum(1 for r in rows if '20261206T031000' <= r['file'] < '20261206T031500' and r['cls'] == 'HIS')}
print(json.dumps(out, indent=1))
