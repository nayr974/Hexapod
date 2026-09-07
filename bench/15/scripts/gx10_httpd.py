# bench/15/scripts/gx10_httpd.py -- task 15 Part B/C, the GX10 test server.
#
#     uv run python bench/15/scripts/gx10_httpd.py        # serves [::]:18999
#     HEXAPOD_CONSOLE=/some/dir uv run python .../gx10_httpd.py
#
# A plain static server on the GX10, rooted at the repo's console/,
# bound to :: (all IPv6 + mapped IPv4) on 18999 so the same server answers on both
# the Wi-Fi address (10.0.0.44) and the head link's IPv6 link-local. The brain itself
# binds only 127.0.0.1 and 10.0.0.44 (BRAIN_HOST), so it cannot answer over the link
# until Part D step 1; this server makes the two paths comparable.
import http.server, socketserver, socket, functools, sys, os

ROOT = os.environ.get(
    "HEXAPOD_CONSOLE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "console"),
)
PORT = 18999

class S(socketserver.ThreadingTCPServer):
    address_family = socket.AF_INET6
    allow_reuse_address = True
    daemon_threads = True
    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        socketserver.ThreadingTCPServer.server_bind(self)

class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *a):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % a)); sys.stderr.flush()

handler = functools.partial(H, directory=ROOT)
with S(("::", PORT), handler) as httpd:
    sys.stderr.write("serving %s on [::]:%d pid=%d\n" % (ROOT, PORT, os.getpid())); sys.stderr.flush()
    httpd.serve_forever()
