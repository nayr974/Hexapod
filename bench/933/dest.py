import sys,re,collections
c=collections.Counter(); q=set()
for line in open(sys.argv[1],errors='replace'):
    m=re.search(r'connect\(\d+, \{sa_family=(AF_INET6?|AF_NETLINK|AF_UNIX)(.*)', line)
    if m:
        fam=m.group(1); r=m.group(2)
        if fam=='AF_UNIX':
            p=re.search(r'sun_path="([^"]*)"',r); c[('unix',p.group(1) if p else '?')]+=1; continue
        if fam=='AF_NETLINK': continue
        port=re.search(r'htons\((\d+)\)',r); a=re.search(r'inet_(?:addr|pton)\((?:AF_INET6, )?"([^"]+)"',r)
        res=re.search(r'\) = (-?\d+)( [A-Z]+)?',line)
        c[(a.group(1) if a else '?', port.group(1) if port else '?', (res.group(2) or res.group(1)).strip() if res else 'unfinished')]+=1
    if 'sendmmsg' in line or 'sendto' in line:
        for name in re.findall(r'((?:\\\d+[A-Za-z0-9-]+)+)\\0', line):
            q.add('.'.join(re.split(r'\\\d+', name)[1:]))
for k,v in sorted(c.items(), key=lambda x:-x[1]): print(v, k)
print("DNS_QUERIES", sorted(q))
