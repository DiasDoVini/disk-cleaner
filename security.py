"""Request validation for the local server.

The server only listens on the loopback interface, but a web page opened in the user's browser
can still try to reach it (cross-site requests, DNS rebinding). Because the app reads the whole
file list and writes marks, every request must:

* carry a ``Host`` header naming the loopback address and the server's own port (blocks DNS
  rebinding, where an attacker's hostname resolves to 127.0.0.1), and
* for anything that changes state (POST), carry an ``Origin`` header equal to the server's own
  origin. A missing or foreign ``Origin`` is rejected (browsers always send it on cross-origin
  and on same-origin POST requests, so only non-browser clients without it are refused).
"""


def allowed_hosts(port):
    return {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}


def check_request(method, headers, port):
    """Return (ok, reason). ``headers`` is any mapping with a case-insensitive ``get``."""
    hosts = allowed_hosts(port)
    host = (headers.get("Host") or "").strip().lower()
    if host not in hosts:
        return False, "unexpected Host header"
    if method.upper() in ("GET", "HEAD", "OPTIONS"):
        return True, ""
    origin = (headers.get("Origin") or "").strip().lower().rstrip("/")
    if not origin:
        return False, "missing Origin header"
    if origin not in {f"http://{h}" for h in hosts}:
        return False, "unexpected Origin header"
    return True, ""
