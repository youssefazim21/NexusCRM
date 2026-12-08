"""Smoke test: boot the server, hit a few endpoints, print results."""
import threading
import urllib.request

from saas_crm.app import create_server

server = create_server(host="127.0.0.1", port=0)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
print(f"Server booted OK on port {port}")

for path in ["/api/health", "/login", "/signup"]:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}") as resp:
        print(f"  GET {path:14s} -> {resp.status}")

server.shutdown()
print("Smoke test passed.")
