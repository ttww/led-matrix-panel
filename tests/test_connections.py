"""Adapter integration tests on isolated loopback endpoints."""

import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

from websockets.sync.server import serve

from led_matrix.connections import subscriptions
from led_matrix.receiver import Receiver


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = Receiver(Path(tmp.name), 0)
        self.addCleanup(self.server.server_close)
        self.links = self.server.connections

    def wait(self, kind, condition):
        until = time.monotonic() + 8
        while time.monotonic() < until:
            with self.server.layout_lock:
                status = self.links.status()[kind]
            if condition(status):
                return status
            time.sleep(.025)
        self.fail(status)

    def test_subscriptions(self):
        rule = {"while": {"any": [{"state": "mqtt.room::watts"}, {"not": {"state": "mqtt.room::temp"}}]},
                "if": {"state": "ha.light.kitchen"}}
        rules = [rule, {"enabled": False, "when": {"state": "mqtt.other"}}]
        self.assertEqual(subscriptions(rules, "mqtt", ["room::temp"]),
                         {"room": {"mqtt.room::watts": "watts", "mqtt.room::temp": "temp"}})
        self.assertEqual(subscriptions(rules, "ha", []), {"light.kitchen": {"ha.light.kitchen": ""}})
        for key in ["a/#/b", "a+", "", "topic::"]:
            with self.assertRaises(ValueError):
                subscriptions([], "mqtt", [key])

    def test_template_sources_subscribe_to_both_adapters(self):
        rules = [{"actions": [{"overlay_source": "mqtt.indoor",
                               "sources": ["ha.sensor.outside", "mqtt.power::watts"]}]}]
        self.assertEqual(set(subscriptions(rules, "mqtt", [])), {"indoor", "power"})
        self.assertEqual(set(subscriptions(rules, "ha", [])), {"sensor.outside"})

    def test_switch_uses_existing_ha_socket_and_receiver_allowlist(self):
        received = []
        sent, finish = threading.Event(), threading.Event()

        def mock_ha(ws):
            ws.send(json.dumps({"type": "auth_required"}))
            ws.recv()
            ws.send(json.dumps({"type": "auth_ok"}))
            for _ in range(2):
                req = json.loads(ws.recv())
                ws.send(json.dumps({"type": "result", "id": req["id"], "success": True,
                                    "result": [{"entity_id": "light.desk", "state": "on"}]}))
            received.append(json.loads(ws.recv(timeout=5)))
            sent.set()
            finish.wait(3)

        with serve(mock_ha, "127.0.0.1", 0) as api:
            threading.Thread(target=api.serve_forever, daemon=True).start()
            config = self.links.public()
            config["ha"].update(enabled=True, url=f"http://127.0.0.1:{api.socket.getsockname()[1]}",
                                token="fixture", write=["light.desk"])
            with self.server.layout_lock:
                self.links.save(config)
            self.wait("ha", lambda s: s["state"] == "Connected")
            with self.server.layout_lock:
                binding = {"action": "ha.toggle", "target": "light.desk"}
                with self.assertRaises(ValueError):
                    self.links.links["ha"].submit(dict(binding, target="light.hall"))
                button = {"id": "test", "module": "button", "x": 0, "y": 0, "width": 128, "height": 128,
                          "events": {"tap": binding}, "settings": {"style": "Switch"}}
                self.server.accept_layout(json.dumps({"windows": [button]}))
                self.assertEqual(self.server.layout.windows[0].content, "on")
                self.server.interact("touch", {"scene": "Default", "etag": self.server.etag,
                                                "event": {"gesture": "tap", "x": .5, "y": .5}})
            self.assertTrue(sent.wait(3))
            finish.set()
            self.assertEqual(received, [{"type": "call_service", "id": 3, "domain": "light",
                                         "service": "toggle", "target": {"entity_id": "light.desk"}}])

    def test_ha_snapshot_changes_and_disconnect(self):
        trigger, finish = threading.Event(), threading.Event()

        def mock_ha(ws):
            def send(**data):
                ws.send(json.dumps(data))
            send(type="auth_required")
            if json.loads(ws.recv()) != {"type": "auth", "access_token": "fixture"}:
                send(type="auth_invalid")
                return
            send(type="auth_ok")
            sub = json.loads(ws.recv())
            send(type="result", id=sub["id"], success=sub["event_type"] == "state_changed")
            req = json.loads(ws.recv())
            send(type="result", id=req["id"], success=req["type"] == "get_states",
                 result=[{"entity_id": "light.desk", "state": "off", "attributes": {"brightness": 0}}])
            if trigger.wait(6):
                send(type="event", event={"data": {"entity_id": "light.desk",
                     "new_state": {"state": "on", "attributes": {"brightness": 80}}}})
            finish.wait(6)

        with serve(mock_ha, "127.0.0.1", 0) as api:
            threading.Thread(target=api.serve_forever, daemon=True).start()
            config = self.links.public()
            config["ha"].update(enabled=True, url=f"http://127.0.0.1:{api.socket.getsockname()[1]}",
                                token="fixture", watch=["light.desk::brightness"])
            with self.server.layout_lock:
                self.server.save_rules([{"name": "Light", "when": {"state": "ha.light.desk", "value": "on"},
                                         "duration": 30, "actions": [{"brightness": 20}]}])
                self.links.save(config)
            first = self.wait("ha", lambda s: s["state"] == "Connected")
            self.assertEqual(first["values"]["ha.light.desk"], "off")
            self.assertEqual(first["messages"], 0)
            catalog = self.links.links["ha"].entities
            self.assertEqual(catalog["light.desk"]["attributes"]["brightness"], 0)
            trigger.set()
            status = self.wait("ha", lambda s: s["messages"] == 1)
            self.assertEqual(status["values"]["ha.light.desk::brightness"], 80)
            self.assertEqual(catalog["light.desk"]["value"], "on")
            self.assertEqual(self.server.input_status()["automations"]["active"][0]["name"], "Light")
            finish.set()
            disconnected = self.wait("ha", lambda s: s["state"] == "Retrying")
            self.assertIsNone(disconnected["values"]["ha.light.desk"])
            self.assertEqual(catalog, {})

    @unittest.skipUnless(shutil.which("mosquitto") and shutil.which("mosquitto_pub"), "Needs Mosquitto")
    def test_real_broker_retained_state_and_subscription_changes(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        broker = subprocess.Popen(["mosquitto", "-p", port], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(broker.wait, 5)
        self.addCleanup(broker.terminate)
        config = self.links.public()
        config["mqtt"].update(enabled=True, host="127.0.0.1", port=int(port))
        with self.server.layout_lock:
            self.links.save(config)
        self.wait("mqtt", lambda s: s["state"] == "Connected")
        def publish(value):
            subprocess.run(["mosquitto_pub", "-h", "127.0.0.1", "-p", port, "-t", "room/load",
                            "-r", "-m", json.dumps({"power": {"watts": value}})], check=True)
        publish(5)
        with self.server.layout_lock:
            first = self.links.browse({"action": "open"})["session"]
            second = self.links.browse({"action": "open"})["session"]
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with self.server.layout_lock:
                result = self.links.browse({"action": "poll", "session": first})
            if result["topics"]:
                break
            time.sleep(.025)
        self.assertEqual(result["topics"]["room/load"]["fields"], {"power.watts": 5})
        self.assertEqual(self.links.status()["mqtt"]["messages"], 0)
        self.assertNotIn("mqtt.room/load", self.server.engine.readings)
        with self.server.layout_lock:
            self.links.browse({"action": "close", "session": first})
            self.assertFalse(self.links.browser.stop.is_set())
            self.links.browse({"action": "close", "session": second})
            self.assertTrue(self.links.browser.stop.is_set())
            self.assertFalse(self.links.browser.topics)
        key = "mqtt.room/+::power.watts"
        with self.server.layout_lock:
            self.server.save_rules([{"name": "Load", "while": {"state": key, "op": "gt", "value": 10},
                                     "actions": [{"brightness": 30}]}])
        self.wait("mqtt", lambda s: s["values"][key] == 5)
        publish(17)
        report = self.wait("mqtt", lambda s: s["values"][key] == 17)
        self.assertEqual(report["messages"], 2)
        self.assertEqual(self.server.input_status()["automations"]["sources"]["Brightness"], "Load")
        with self.server.layout_lock:
            self.server.save_rules([])
        self.assertNotIn(key, self.server.engine.readings)

        config["mqtt"].update(watch=["room/set"], write=["room/set"])
        with self.server.layout_lock:
            self.links.save(config)
        self.wait("mqtt", lambda s: s["state"] == "Connected")
        with self.server.layout_lock:
            link = self.links.links["mqtt"]
            command = {"action": "mqtt.publish", "target": "room/set", "payload": "ON"}
            with self.assertRaises(ValueError):
                link.submit(dict(command, target="other/set"))
            link.submit(command)
        self.wait("mqtt", lambda s: s["values"]["mqtt.room/set"] == "ON")

    def test_expired_mqtt_messages_leave_no_stale_state(self):
        from unittest.mock import patch
        key = "mqtt.solar"
        config = self.links.public()
        config["mqtt"].update(watch=["solar"], timeout=10)
        self.links.save(config)
        with patch("led_matrix.connections.time.monotonic", return_value=100) as tick:
            self.links.links["mqtt"].receive({key: 12})
            self.assertEqual(self.links.status()["mqtt"]["values"][key], 12)
            tick.return_value = 110
            self.assertEqual(self.links.status()["mqtt"]["stale"], [key])
            self.assertIsNone(self.links.status()["mqtt"]["values"][key])
            self.assertNotIn(key, self.server.engine.values(110))
            self.links.links["mqtt"].receive({key: 15})
            self.assertEqual(self.links.status()["mqtt"]["stale"], [])
