"""Hardware HTTP client and private receiver-to-supervisor messages."""

import json
import os
import select
import stat
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from urllib.parse import urlsplit

MAX_REQUEST = 8192
MAX_RESPONSE = 65536
DEFAULT_PORT = 8765


def hardware_target(address, default_port=DEFAULT_PORT):
    target = urlsplit("//" + address.strip())
    if (not target.hostname or target.username is not None or target.password is not None
            or target.path or target.query or target.fragment or any(c.isspace() for c in address.strip())):
        raise ValueError("Enter a host or host:port")
    port = default_port if target.port is None else target.port
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    host = f"[{target.hostname}]" if ":" in target.hostname else target.hostname
    return f"{host}:{port}"


def read_message(stream, limit=MAX_REQUEST):
    data = stream.readline(limit + 1)
    if len(data) > limit or not data.endswith(b"\n"):
        raise ValueError("Incomplete or oversized hardware message")
    result = json.loads(data)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return result


def manual_profile_path(uid):
    state = Path(f"/var/lib/led-matrix-manual-{uid}")
    state.mkdir(mode=0o700, exist_ok=True)
    info = state.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ValueError(f"Unsafe hardware profile directory: {state}")
    state.chmod(0o700)
    return state / "hardware.json"


def poll_control(control, incoming, dispatch):
    if not select.select([control], [], [], 0)[0]:
        return
    try:
        try:
            response = dispatch(read_message(incoming))
        except (ValueError, RecursionError) as exc:
            response = {"status": 400, "error": str(exc)}
        except (OSError, RuntimeError) as exc:
            response = {"status": 500, "error": str(exc)}
        control.sendall(json.dumps(response).encode() + b"\n")
    except OSError:
        # The receiver can exit while the supervisor is applying a profile.
        pass


class HardwareBridge:
    def __init__(self, control, incoming):
        self.control = control
        self.incoming = incoming
        self.lock = Lock()
        self.connected = True

    def request(self, action, profile=None, *, prepare=None):
        if not self.lock.acquire(blocking=False):
            return 503, {"error": "A hardware request is already in progress"}
        rollback = None
        try:
            if not self.connected:
                return 503, {"error": "Hardware supervisor is unavailable"}
            request = {"action": action, "profile": profile}
            data = json.dumps(request).encode() + b"\n"
            if len(data) > MAX_REQUEST:
                return 413, {"error": "Oversized hardware profile"}
            self.control.sendall(data)
            response = read_message(self.incoming, MAX_RESPONSE)
            if response.get("status") == 100:
                try:
                    rollback = prepare(response["inputs"])
                    confirmation = {"ok": True}
                except (KeyError, OSError, RuntimeError, TypeError) as exc:
                    confirmation = {"error": str(exc)}
                self.control.sendall(json.dumps(confirmation).encode() + b"\n")
                response = read_message(self.incoming, MAX_RESPONSE)
            status = response.pop("status", 200)
            if status == 200:
                rollback = None
            return status, response
        except (OSError, ValueError):
            self.connected = False
            return 503, {"error": "Hardware supervisor is unavailable"}
        finally:
            try:
                if rollback is not None:
                    rollback()
            finally:
                self.lock.release()


def write_profile(path, options):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(options, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def receiver_request(address, method, path, body=None, timeout=25):
    host, port = hardware_target(address).rsplit(":", 1)
    connection = HTTPConnection(host.strip("[]"), int(port), timeout=timeout)
    try:
        connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        data = response.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE:
            raise ValueError("Oversized receiver response")
        if response.status == 204:
            return None
        if response.status == 404:
            resource = "Hardware" if path == "/hardware" else "Input"
            raise RuntimeError(f"{resource} endpoint unavailable. Start the updated matrix process on this host and port.")
        if response.status != 200 and not data:
            raise RuntimeError(f"Receiver request failed (HTTP {response.status})")
        details = json.loads(data)
        if not isinstance(details, dict):
            raise ValueError("Invalid response from the hardware service")
        if response.status != 200:
            raise RuntimeError(details.get("error", f"Hardware request failed (HTTP {response.status})"))
    except HTTPException as exc:
        raise RuntimeError("Invalid reply from the matrix HTTP port") from exc
    finally:
        connection.close()
    return details


def http_request(address, request):
    action = request["action"]
    method = "GET" if action == "read" else "PUT"
    path = "/hardware/inputs" if action == "apply_inputs" else "/hardware"
    body = None if method == "GET" else json.dumps(request["profile"]).encode()
    details = receiver_request(address, method, path, body)
    if details is None or not all(isinstance(details.get(key), dict)
                                  for key in ("profile", "cli", "defaults", "overrides")):
        raise ValueError("The hardware service must be updated to report parameter sources")
    return details
