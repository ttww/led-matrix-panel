import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from led_matrix.inputs import check_input_pins, load_inputs, sample_lux, watch_inputs
from led_matrix.receiver import Receiver


class InputTests(unittest.TestCase):
    def test_gpio_events_and_motion_reach_receiver(self):
        buttons = {pin: Mock() for pin in (16, 21, 26, 14)}
        for device in buttons.values():
            device.__enter__ = Mock(return_value=device)
            device.__exit__ = Mock()
        buttons[14].is_active = False
        gpio = types.SimpleNamespace(DigitalInputDevice=lambda pin, **kwargs: buttons[pin])
        options = {"previous": 16, "next": 21, "power": 26, "motion": 14}
        with tempfile.TemporaryDirectory() as tmp, Receiver(Path(tmp), 0) as receiver:
            with patch.dict(sys.modules, {"gpiozero": gpio}), watch_inputs(
                options, receiver.press, receiver.set_motion, receiver.set_lux
            ):
                self.assertFalse(receiver.input_status()["motion"])
                buttons[14].when_activated()
                buttons[16].when_activated()
                buttons[21].when_activated()
                buttons[26].when_activated()
                state = receiver.input_status()
                self.assertTrue(state["motion"])
                self.assertFalse(state["power"])
                self.assertEqual(
                    [(event["source"], event["button"]) for event in state["events"]],
                    [("gpio", "previous"), ("gpio", "next"), ("gpio", "power")],
                )
                buttons[14].when_deactivated()
                self.assertFalse(receiver.input_status()["motion"])

    def test_lux_reading_and_device_configuration(self):
        bus = Mock()
        bus.__enter__ = Mock(return_value=bus)
        bus.__exit__ = Mock()
        bus.read_word_data.return_value = 100
        smbus = types.SimpleNamespace(SMBus=Mock(return_value=bus))
        stop = Mock()
        stop.is_set.side_effect = [False, False, True, True]
        stop.wait.return_value = False
        update = Mock()
        with patch.dict(sys.modules, {"smbus2": smbus}):
            sample_lux(1, update, stop)
        smbus.SMBus.assert_called_once_with(1)
        bus.write_word_data.assert_called_once_with(0x10, 0x00, 0x1000)
        bus.read_word_data.assert_called_once_with(0x10, 0x04)
        update.assert_called_once_with(53.76)

    def test_regular_mapping_checks_inputs_and_i2c(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inputs.json"
            path.write_text('{"previous":16,"veml7700_bus":1}', encoding="utf-8")
            options = load_inputs(path)
        check_input_pins(options, {"hardware_mapping": "regular", "parallel": 2})
        with self.assertRaisesRegex(ValueError, "2, 3, 16"):
            check_input_pins(options, {"hardware_mapping": "regular", "parallel": 3})
