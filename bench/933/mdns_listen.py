# Passive, non-root: receive copies of mDNS multicast on enP7s7 and report source address per sender. No payload saved.
import socket, struct, time, sys, collections
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try: s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
except Exception as e: print("no reuseport", e)
s.bind(("", 5353))
s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack("4s4s", socket.inet_aton("224.0.0.251"), socket.inet_aton("192.168.88.3")))
s.settimeout(1.0)
seen = collections.Counter(); oak = collections.Counter()
end = time.time() + float(sys.argv[1])
while time.time() < end:
    try: data, addr = s.recvfrom(9000)
    except socket.timeout: continue
    seen[addr[0]] += 1
    if b"oakagent" in data or b"2869298535" in data: oak[addr[0]] += 1
print("mdns_v4_senders", dict(seen)); print("oak_v4_senders", dict(oak))
