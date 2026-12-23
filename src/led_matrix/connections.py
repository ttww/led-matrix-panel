"""MQTT and Home Assistant state sources and opt-in room controls."""

import json
import re
import time
from datetime import datetime
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from urllib.parse import urlsplit
from uuid import uuid4

import paho.mqtt.client as mqtt
from websockets.sync.client import connect

from .automations import require, scalar
from .layout import write_layout
from .touch import valid_target

DEFAULTS = {
    "mqtt": {"enabled": False, "host": "", "port": 1883, "tls": False, "timeout": 0,
             "username": "", "password": "", "watch": [], "write": []},
    "ha": {"enabled": False, "url": "", "token": "", "watch": [], "write": []},
}
SECRETS = {"mqtt": "password", "ha": "token"}


def sources(condition):
    if "state" in condition:
        yield condition["state"]
    elif "not" in condition:
        yield from sources(condition["not"])
    else:
        for child in condition.get("all", condition.get("any", [])):
            yield from sources(child)


def subscriptions(rules, kind, watch):
    keys = set(watch)
    for rule in rules:
        if rule.get("enabled", True):
            for field in ("while", "when", "if"):
                for key in sources(rule.get(field, {})):
                    if key.startswith(kind + "."):
                        keys.add(key[len(kind)+1:])
            for action in rule.get("actions", []):
                primary = action.get("content_source", action.get("overlay_source", ""))
                for key in (primary, *action.get("sources", [])):
                    if key.startswith(kind + "."):
                        keys.add(key[len(kind)+1:])
    targets = {}
    for key in sorted(keys):
        topic, sep, path = key.partition("::")
        require(topic and len(key) <= 512 and "\0" not in key and (not sep or path),
                f"Invalid {kind} source")
        if kind == "ha":
            require(re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", topic), "Expected domain.entity_id")
        else:
            for part in topic.split("/"):
                require(("+" not in part or part == "+") and
                        ("#" not in part or part == "#" and topic.endswith("#") and topic.count("#") == 1),
                        "Invalid MQTT wildcard")
        targets.setdefault(topic, {})[kind + "." + key] = path
    return targets


def validate_sources(rules):
    for kind in DEFAULTS:
        subscriptions(rules, kind, [])


def configuration(data, previous):
    require(isinstance(data, dict) and data.keys() == DEFAULTS.keys(), "Expected mqtt and ha settings")
    result = {}
    for kind, defaults in DEFAULTS.items():
        raw = data[kind]
        require(isinstance(raw, dict) and raw.keys() <= defaults.keys(), "Invalid connection fields")
        cfg = {**defaults, **raw}
        require(all(type(cfg[k]) is type(v) for k, v in defaults.items()), "Invalid connection settings")
        require(all(isinstance(key, str) for key in cfg["watch"]), "Expected a list of source names")
        subscriptions([], kind, cfg["watch"])
        require(all(valid_target(kind, value) for value in cfg["write"]),
                "Allow only specific MQTT topics or light, switch and input_boolean entities")
        secret = SECRETS[kind]
        identity = ("host", "port", "tls", "username") if kind == "mqtt" else ("url",)
        old = previous[kind]
        if secret not in raw and old[secret]:
            require(all(old[k] == cfg[k] for k in identity), "Re-enter credentials for a changed endpoint")
            cfg[secret] = old[secret]
        if kind == "mqtt":
            require(0 <= cfg["timeout"] <= 604800, "MQTT timeout must be 0–604800 seconds")
            require(1 <= cfg["port"] <= 65535, "Invalid MQTT port")
            require(not cfg["enabled"] or re.fullmatch(r"[\w.:-]+", cfg["host"]), "Enter an MQTT hostname")
            require(not cfg[secret] or cfg["username"], "MQTT password requires a username")
        elif cfg["enabled"]:
            url = urlsplit(cfg["url"])
            require(url.scheme in ("https", "http", "ws", "wss") and url.hostname and
                    url.username is None and not url.query and not url.fragment and url.port != 0
                    and url.path in ("", "/", "/api/websocket"), "Enter the Home Assistant base URL")
            require(cfg[secret].strip(), "Enter a Home Assistant access token")
        result[kind] = cfg
    return result


def extract(value, path):
    for part in path.split(".") if path else ():
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    if isinstance(value, str) and len(value) > 4096:
        return None
    return value if scalar(value) else None


class Link:
    """One generation of a connection. Obsolete workers cannot publish updates."""

    def __init__(self, server, kind, config, targets):
        self.server, self.kind = server, kind
        self.config, self.targets = config, targets
        self.stop = Event()
        self.entities = {}
        self.commands = Queue(maxsize=8)
        self.status = {"state": "Disabled", "messages": 0, "last": None, "error": None,
                       "values": {key: None for group in targets.values() for key in group}}

    def report(self, state, error=None):
        with self.server.layout_lock:
            if self.stop.is_set():
                return
            self.status.update(state=state, error=error)
            if state == "Retrying":
                self.clear()

    def clear(self):
        self.entities.clear()
        self.commands = Queue(maxsize=8)
        for key in self.status["values"]:
            self.server.engine.readings.pop(key, None)
            self.status["values"][key] = None
        self.server.effective()

    def receive(self, values, snapshot=False, count=True):
        with self.server.layout_lock:
            if self.stop.is_set():
                return
            if count:
                self.status["messages"] += 1
                self.status["last"] = datetime.now().astimezone().isoformat(timespec="seconds")
            tick = time.monotonic()
            for key, value in values.items():
                self.server.engine.update(key, value, tick, ttl=self.config.get("timeout") or None,
                                          snapshot=snapshot, message=self.kind == "mqtt")
                self.status["values"][key] = value[:200] if isinstance(value, str) else value
            self.server.effective()

    def run(self):
        delay = 1
        while not self.stop.is_set():
            self.report("Connecting")
            try:
                if self.kind == "mqtt":
                    self.mqtt_session()
                else:
                    self.ha_session()
                return
            except Exception as exc:
                if self.status["state"] == "Connected":
                    delay = 1
                reason = "Authentication failed" if isinstance(exc, PermissionError) else type(exc).__name__
                self.report("Retrying", reason)
                self.stop.wait(delay)
                delay = min(60, delay * 2)

    def submit(self, binding):
        """Called under the layout lock. Never block rendering on network I/O."""
        if binding["target"] not in self.config["write"]:
            raise ValueError("Target not allowed in Connections")
        if self.stop.is_set() or self.status["state"] != "Connected":
            raise ValueError("Connection unavailable")
        try:
            self.commands.put_nowait((time.monotonic() + 2, binding))
        except Full:
            raise ValueError("Too many pending commands") from None

    def pending(self):
        while not self.stop.is_set():
            try:
                expiry, binding = self.commands.get_nowait()
            except Empty:
                return
            if time.monotonic() <= expiry:
                yield binding

    def mqtt_session(self):
        cfg = self.config
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        client.connect_timeout = 6
        if cfg["username"]:
            client.username_pw_set(cfg["username"], cfg["password"])
        if cfg["tls"]:
            client.tls_set()

        def connected(client, userdata, flags, reason, properties):
            if reason.is_failure:
                raise PermissionError
            if self.targets:
                client.subscribe([(topic, 0) for topic in self.targets])
            else:
                self.report("Connected")

        def subscribed(client, userdata, mid, reasons, properties):
            if any(reason.is_failure for reason in reasons):
                raise PermissionError
            self.report("Connected")

        def message(client, userdata, msg):
            text = ""
            try:
                if len(msg.payload) <= 65536:
                    text = msg.payload.decode("utf-8")
                payload = json.loads(text)
            except (ValueError, RecursionError):
                payload = text or None
            self.on_payload(msg, payload)

        client.on_connect, client.on_subscribe, client.on_message = connected, subscribed, message
        try:
            client.connect(cfg["host"], cfg["port"], keepalive=30)
            deadline = time.monotonic() + 12
            while not self.stop.is_set():
                for binding in self.pending():
                    result = client.publish(binding["target"], binding["payload"], qos=0, retain=False)
                    if result.rc != mqtt.MQTT_ERR_SUCCESS:
                        raise ConnectionError
                if client.loop(timeout=0.1 if cfg["write"] else 0.5) != mqtt.MQTT_ERR_SUCCESS:
                    raise ConnectionError
                if self.status["state"] != "Connected" and time.monotonic() > deadline:
                    raise TimeoutError
        finally:
            client.disconnect()

    def on_payload(self, msg, payload):
        values = {}
        for topic, keys in self.targets.items():
            if mqtt.topic_matches_sub(topic, msg.topic):
                for key, path in keys.items():
                    values[key] = extract(payload, path)
        if values:
            self.receive(values, snapshot=msg.retain)

    @staticmethod
    def ha_state(item):
        state = (item or {}).get("state")
        if state in ("unknown", "unavailable", None):
            return None
        if isinstance(state, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", state):
            state = float(state)
        return extract(state, "")

    def ha_values(self, entity, item):
        state = self.ha_state(item)
        attrs = item.get("attributes") if state is not None else None
        return {key: extract(attrs, path) if path else state
                for key, path in self.targets[entity].items()}

    def catalog_entry(self, item):
        attrs = item.get("attributes", {})
        # Never forward complete HA records, URLs, credentials or tracking coordinates.
        fields = {}
        for key, value in attrs.items():
            if (not re.fullmatch(r"[a-z0-9_]+", key) or
                    re.search(r"token|secret|password|url|picture|latitude|longitude|address|api_key", key)):
                continue
            if scalar(value) and len(str(value)) <= 128 and extract(value, "") is not None:
                fields[key] = value
        state = self.ha_state(item)
        return {"value": state[:128] if isinstance(state, str) else state, "attributes": fields}

    def ha_session(self):
        url = urlsplit(self.config["url"])
        scheme = "wss" if url.scheme in ("https", "wss") else "ws"
        with connect(f"{scheme}://{url.netloc}/api/websocket", proxy=None, open_timeout=6,
                     close_timeout=1, max_size=32 * 1024 * 1024) as ws:
            if json.loads(ws.recv(timeout=8))["type"] != "auth_required":
                raise ValueError
            ws.send(json.dumps({"type": "auth", "access_token": self.config["token"]}))
            if json.loads(ws.recv(timeout=8))["type"] != "auth_ok":
                raise PermissionError
            ws.send(json.dumps({"id": 1, "type": "subscribe_events", "event_type": "state_changed"}))
            if not json.loads(ws.recv(timeout=8)).get("success"):
                raise PermissionError
            ws.send(json.dumps({"id": 2, "type": "get_states"}))
            command_id = 2
            ready = False
            deadline = time.monotonic() + 15
            while not self.stop.is_set():
                if not ready and time.monotonic() > deadline:
                    raise TimeoutError
                for binding in self.pending():
                    command_id += 1
                    target = binding["target"]
                    ws.send(json.dumps({"id": command_id, "type": "call_service",
                                        "domain": target.split(".")[0], "service": binding["action"].split(".")[1],
                                        "target": {"entity_id": target}}))
                try:
                    data = json.loads(ws.recv(timeout=0.1 if self.config["write"] else 0.5))
                except TimeoutError:
                    continue
                if data.get("type") == "result" and data.get("id") == 2:
                    if not data.get("success"):
                        raise PermissionError
                    values = {}
                    entries = {}
                    for item in data["result"]:
                        entity = item["entity_id"]
                        entries[entity] = self.catalog_entry(item)
                        if entity in self.targets:
                            values.update(self.ha_values(entity, item))
                    with self.server.layout_lock:
                        self.entities = entries
                    self.receive(values, snapshot=True, count=False)
                    self.report("Connected")
                    ready = True
                elif ready and data.get("type") == "result":
                    self.report("Connected", None if data.get("success") else "Home Assistant command failed")
                elif ready and data.get("type") == "event":
                    event = data["event"]["data"]
                    entity = event["entity_id"]
                    item = event.get("new_state")
                    entry = self.catalog_entry(item) if item else None
                    with self.server.layout_lock:
                        if entry:
                            self.entities[entity] = entry
                        else:
                            self.entities.pop(entity, None)
                    if entity in self.targets:
                        self.receive(self.ha_values(entity, item))


class TopicBrowser(Link):
    """Short-lived clean MQTT session, isolated from rule subscriptions."""

    def __init__(self, server, cfg):
        super().__init__(server, "mqtt", cfg, {"#": {}})
        self.lock = Lock()
        self.sessions = {}
        self.topics = {}
        self.limited = False

    def clear(self):
        # A retry keeps the last observed samples until the browser closes.
        pass

    def on_payload(self, msg, payload):
        if len(msg.topic) > 512 or msg.topic.count("/") > 64:
            self.limited = True
            return
        fields = {}

        def visit(item, path, depth):
            if len(fields) >= 32 or depth > 8:
                return
            if isinstance(item, dict):
                for key, child in item.items():
                    if key and "." not in key and len(key) <= 128:
                        visit(child, f"{path}.{key}" if path else key, depth + 1)
            elif scalar(item) and len(msg.topic) + len(path) + (2 if path else 0) <= 512:
                fields[path] = item[:256] if isinstance(item, str) else item

        visit(payload, "", 0)
        with self.lock:
            if self.stop.is_set():
                return
            self.status["messages"] += 1
            if len(self.topics) >= 4096 and msg.topic not in self.topics:
                self.limited = True
                return
            self.topics[msg.topic] = {"revision": self.status["messages"], "fields": fields,
                                      "retained": msg.retain}

    def poll(self, session, since):
        require(isinstance(session, str) and session in self.sessions, "Browser closed. Open it again.")
        require(type(since) is int and since >= 0, "Invalid revision")
        self.sessions[session] = time.monotonic() + 12
        with self.lock:
            return {"session": session, "state": self.status["state"], "error": self.status["error"],
                    "revision": self.status["messages"], "limited": self.limited,
                    "topics": {k: v for k, v in self.topics.items() if v["revision"] > since}}

    def expire(self):
        while not self.stop.wait(1):
            with self.server.layout_lock:
                now = time.monotonic()
                self.sessions = {key: end for key, end in self.sessions.items() if end > now}
                if not self.sessions:
                    self.close()

    def close(self):
        self.stop.set()
        self.sessions.clear()
        with self.lock:
            self.topics.clear()


class Connections:
    """Read and replace configuration under the receiver's layout lock."""

    def __init__(self, server):
        self.server = server
        self.path = server.directory / "connections.json"
        self.links = {}
        self.browser = None
        self.etag = f'"{uuid4().hex}"'
        self.config = DEFAULTS
        self.error = None
        if self.path.exists():
            try:
                self.config = configuration(json.loads(self.path.read_text(encoding="utf-8")), DEFAULTS)
            except (ValueError, OSError, RecursionError):
                self.error = "Check connections.json"

    def browse(self, data):
        require(isinstance(data, dict), "Expected browser action")
        action = data.get("action")
        if action == "open":
            cfg = self.config["mqtt"]
            require(cfg["enabled"], "Enable MQTT under Connections first.")
            if not self.browser or self.browser.stop.is_set():
                self.browser = TopicBrowser(self.server, cfg)
                self.browser.status["state"] = "Connecting"
                Thread(target=self.browser.run, name="mqtt-browser", daemon=True).start()
                Thread(target=self.browser.expire, name="mqtt-expiry", daemon=True).start()
            session = uuid4().hex
            self.browser.sessions[session] = time.monotonic() + 12
            return self.browser.poll(session, 0)
        require(self.browser is not None, "Browser is closed")
        session = data.get("session")
        if action == "close" and isinstance(session, str):
            self.browser.sessions.pop(session, None)
            if not self.browser.sessions:
                self.browser.close()
            return {}
        require(action == "poll", "Invalid browser action")
        return self.browser.poll(session, data.get("since", 0))

    def public(self):
        return {kind: {k: v for k, v in cfg.items() if k != SECRETS[kind]}
                for kind, cfg in self.config.items()}

    def status(self):
        tick = time.monotonic()
        result = {}
        for kind, link in self.links.items():
            values = link.status["values"].copy()
            stale = []
            for key in values:
                reading = self.server.engine.readings.get(key)
                if reading and tick >= reading.expires:
                    values[key] = None
                    stale.append(key)
            result[kind] = {**link.status, "values": values, "stale": stale,
                            "error": self.error or link.status["error"]}
        return result

    def save(self, data):
        config = configuration(data, self.config)
        write_layout(self.path, config)
        if self.browser and self.config["mqtt"] != config["mqtt"]:
            self.browser.close()
        self.config, self.error = config, None
        self.etag = f'"{uuid4().hex}"'
        self.refresh()

    def refresh(self):
        for kind, cfg in self.config.items():
            targets = subscriptions(self.server.engine.rules, kind, cfg["watch"])
            old = self.links.get(kind)
            if old:
                if old.config == cfg and old.targets == targets:
                    continue
                old.stop.set()
                old.clear()
            link = self.links[kind] = Link(self.server, kind, cfg, targets)
            if cfg["enabled"]:
                link.status["state"] = "Connecting"
                Thread(target=link.run, name=kind, daemon=True).start()

    def close(self):
        if self.browser:
            self.browser.close()
        for link in self.links.values():
            link.stop.set()
