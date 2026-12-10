import socket, sys, time
host = sys.argv[1]
for port in [int(p) for p in sys.argv[2].split(",")]:
    fam = socket.AF_INET6 if ":" in host else socket.AF_INET
    s = socket.socket(fam, socket.SOCK_STREAM); s.settimeout(3)
    t = time.time()
    try:
        ai = socket.getaddrinfo(host, port, fam, socket.SOCK_STREAM)[0][4]
        s.connect(ai); r = "OPEN"
    except Exception as e: r = type(e).__name__ + ":" + str(e)[:60]
    finally: s.close()
    print(f"tcp {host} {port} {r} {round((time.time()-t)*1000)}ms")
