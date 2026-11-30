import sys, gguf
def load(p):
    r = gguf.GGUFReader(p)
    t = {x.name: (x.tensor_type.name, tuple(int(s) for s in x.shape)) for x in r.tensors}
    kv = {}
    for k, f in r.fields.items():
        try:
            v = f.contents()
        except Exception:
            v = '?'
        if isinstance(v, list) and len(v) > 8: v = f'list[{len(v)}]'
        kv[k] = v
    return t, kv
a, ka = load(sys.argv[1]); b, kb = load(sys.argv[2])
print('only in A:', {k: a[k] for k in a.keys() - b.keys()})
print('only in B:', {k: b[k] for k in b.keys() - a.keys()})
print('type/shape diffs:', [(k, a[k], b[k]) for k in a.keys() & b.keys() if a[k] != b[k]][:10])
print('kv only A:', sorted(ka.keys() - kb.keys())); print('kv only B:', sorted(kb.keys() - ka.keys()))
for k in sorted(ka.keys() & kb.keys()):
    if ka[k] != kb[k] and not k.startswith('GGUF.'): print('kv diff', k, repr(ka[k])[:100], '|', repr(kb[k])[:100])
