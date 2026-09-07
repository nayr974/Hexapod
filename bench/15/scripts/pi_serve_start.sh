set -e
mkdir -p /tmp/bench15
head -c 10485760 /dev/urandom > /tmp/bench15/bench15-throughput-10MB.bin
ls -l /tmp/bench15/bench15-throughput-10MB.bin
sha256sum /tmp/bench15/bench15-throughput-10MB.bin
nohup python3 -m http.server 18999 --bind :: --directory /tmp/bench15 \
    > /tmp/bench15/httpd.log 2>&1 &
echo "PI_HTTPD_PID=$!"
sleep 1
curl -s -o /dev/null -w "self test: http=%{http_code} size=%{size_download} time=%{time_total}\n" \
    http://127.0.0.1:18999/bench15-throughput-10MB.bin
ss -tlnp 2>/dev/null | grep 18999 || true
date -u +%Y-%m-%dT%H:%M:%SZ
