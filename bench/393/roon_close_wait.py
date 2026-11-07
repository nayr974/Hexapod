# A bare websocket to the Roon core's /api (no registration, nothing sent but
# the handshake and a close), timed the way roonapi closes it.
import threading, time, websocket
URL = "ws://10.0.0.31:9330/api"
print("websocket-client", websocket.__version__)
for label, kwargs in (("library default (timeout=3)", {}), ("timeout=0", {"timeout": 0})):
    opened = threading.Event()
    app = websocket.WebSocketApp(URL, on_open=lambda ws: opened.set())
    t = threading.Thread(target=app.run_forever, kwargs={"ping_interval": 10}, daemon=True)
    t.start()
    if not opened.wait(5):
        print(label, "never opened"); continue
    time.sleep(0.5)
    t0 = time.monotonic(); app.close(**kwargs); took = time.monotonic() - t0
    t.join(5)
    print(f"{label}: close took {took:.3f} s; reader thread alive after: {t.is_alive()}")
