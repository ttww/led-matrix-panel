import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import MagicMock, Mock, call, patch

from led_matrix.inputs import load_inputs, watch_esp32


class InputTests(unittest.TestCase):
    def test_default_and_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inputs.json"
            self.assertEqual(load_inputs(path, missing_ok=True), {"esp32_port": "auto"})
            with self.assertRaises(FileNotFoundError):
                load_inputs(path)
            path.write_text('{}')
            self.assertEqual(load_inputs(path), {})
            path.write_text('{"esp32_port":"auto"}')
            self.assertEqual(load_inputs(path), {"esp32_port": "auto"})

    def test_auto_hotplug_and_reconnect(self):
        stop = Event()
        serial = MagicMock()
        device = serial.Serial.return_value.__enter__.return_value
        device.read_until.side_effect = [OSError("unplugged"), b'{"lux":42}\n']
        lux = Mock(side_effect=lambda value: stop.set() if value == 42 else None)
        with patch.dict(sys.modules, {"serial": serial}), patch.object(stop, "wait"), \
                patch("led_matrix.inputs.detect_esp32", side_effect=[None, "/dev/ttyACM0", "/dev/ttyACM1"]), \
                self.assertLogs("led_matrix.inputs", level="WARNING"):
            watch_esp32("auto", Mock(), lux, stop)
        self.assertEqual([c.args[0] for c in serial.Serial.call_args_list], ["/dev/ttyACM0", "/dev/ttyACM1"])
        self.assertEqual(lux.call_args_list, [call(None), call(42)])

    def test_auto_only_selects_one_native_device(self):
        from led_matrix.inputs import detect_esp32

        ports = [Mock(vid=0x303A, pid=1, device="/dev/other"), Mock(vid=None, pid=None)]
        with patch("serial.tools.list_ports.comports", return_value=ports):
            self.assertIsNone(detect_esp32())
            ports.append(Mock(vid=0x303A, pid=0x1001, device="/dev/ttyACM1"))
            self.assertEqual(detect_esp32(), "/dev/ttyACM1")
            ports.append(Mock(vid=0x303A, pid=0x1001, device="/dev/ttyACM2"))
            with self.assertRaisesRegex(OSError, "Multiple"):
                detect_esp32()

    def test_serial_events_and_lux(self):
        stop = Event()
        serial = MagicMock()
        device = serial.Serial.return_value.__enter__.return_value
        device.read_until.side_effect = [
            b"boot message\n", b'{"lux":12.5}\n', b'{"button":"pre', b'vious"}\n',
            b'{"button":"unknown"}\n', b'{"button":"next"}\n', b'{"button":"power"}\n',
            b'{"lux":null}\n',
        ]
        press = Mock()
        lux = Mock(side_effect=lambda value: stop.set() if value is None else None)
        with patch.dict(sys.modules, {"serial": serial}):
            watch_esp32("/dev/ttyACM0", press, lux, stop)
        self.assertEqual(press.call_args_list, [call(name, "esp32") for name in ("previous", "next", "power")])
        self.assertEqual(lux.call_args_list, [call(12.5), call(None)])

    def test_old_assignments_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inputs.json"
            path.write_text('{"previous":16,"veml7700_bus":1,"esp32_port":"/dev/ttyACM0"}')
            with self.assertLogs("led_matrix.inputs", level="WARNING"):
                self.assertEqual(load_inputs(path), {"esp32_port": "/dev/ttyACM0"})

    def test_invalid_port(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inputs.json"
            path.write_text('{"esp32_port":42}')
            with self.assertRaisesRegex(ValueError, "esp32_port"):
                load_inputs(path)
