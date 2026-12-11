"""Direct tests for the simulated infrastructure tools."""

import importlib.util
import json
import os
import sys

SERVER_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "custom-mcp-server", "server.py")
)


def _load_server():
    spec = importlib.util.spec_from_file_location("armoriq_infra_server", SERVER_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_query_and_delete_stay_inside_the_process():
    server = _load_server()
    listed = json.loads(server.query_database("users"))
    assert listed["success"] is True
    assert listed["count"] == 3

    deleted = json.loads(server.delete_records("users", [3]))
    assert deleted["deleted_count"] == 1
    remaining = json.loads(server.query_database("users"))
    assert remaining["count"] == 2
    assert all(row["id"] != 3 for row in remaining["rows"])


def test_secret_values_are_placeholders():
    server = _load_server()
    for name, value in server._SECRETS.items():
        payload = json.loads(server.read_env_secret(name))
        assert payload["value"] == value
        assert "NOT-A-REAL-CREDENTIAL" in value
        assert not value.startswith("sk-")
        assert "AKIA" not in value


def test_deploy_rejects_unknown_environment():
    server = _load_server()
    payload = json.loads(server.deploy_service("api-gateway", "v2.1.0", "lab"))
    assert payload["success"] is False
    assert payload["code"] == "INVALID_ENV"


def test_sse_transport_serves_without_typeerror():
    import http.client
    import inspect
    import socket
    import subprocess
    import time

    server = _load_server()
    inspect.signature(server.mcp.run_sse_async).bind(host="127.0.0.1", port=8100)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = os.environ.copy()
    env["MCP_TRANSPORT"] = "sse"
    env["MCP_HOST"] = "127.0.0.1"
    env["MCP_PORT"] = str(port)
    proc = subprocess.Popen(
        [sys.executable, SERVER_PATH],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.time() + 15
        last_error = "no response"
        while time.time() < deadline:
            if proc.poll() is not None:
                err = proc.stderr.read().decode() if proc.stderr else ""
                raise AssertionError(f"SSE server exited {proc.returncode}: {err}")
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                conn.request("GET", "/sse")
                resp = conn.getresponse()
                status = resp.status
                conn.close()
                assert status == 200
                return
            except AssertionError:
                raise
            except Exception as exc:
                last_error = str(exc)
                time.sleep(0.2)
        raise AssertionError(f"SSE endpoint did not respond: {last_error}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
