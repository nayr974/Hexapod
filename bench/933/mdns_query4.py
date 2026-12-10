# Send one IPv4 mDNS PTR query for _oakagent._tcp.local from 192.168.88.3, listen 8 s, report IPv4 sources of any reply mentioning oakagent and any A records in them.
import socket, struct, time
def qname(n): return b"".join(bytes([len(p)])+p.encode() for p in n.split("."))+b"\0"
q = struct.pack(">HHHHHH",0,0,1,0,0,0)+qname("_oakagent._tcp.local")+struct.pack(">HH",12,1)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
s.bind(("",5353))
s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack("4s4s", socket.inet_aton("224.0.0.251"), socket.inet_aton("192.168.88.3")))
s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton("192.168.88.3"))
s.sendto(q, ("224.0.0.251",5353)); s.settimeout(1)
end=time.time()+8; hits={}
while time.time()<end:
    try: d,a=s.recvfrom(9000)
    except socket.timeout: continue
    if b"oakagent" in d and a[0] not in ("192.168.88.3","10.0.0.46","127.0.0.1"):
        hits[a[0]]=hits.get(a[0],0)+1
print("oak_ipv4_reply_sources", hits)
