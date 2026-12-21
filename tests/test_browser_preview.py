import unittest
from pathlib import Path

from led_matrix.sync import Publisher


class BrowserPreviewTests(unittest.TestCase):
    def test_receiver_browser_follows_the_publisher_endpoint(self):
        direct = Publisher(Path("."), 8877, "ledi.local")
        tunnel = Publisher(Path("."), 8765, "pi@ledi", ssh=True)
        self.addCleanup(direct.close)
        self.addCleanup(tunnel.close)

        self.assertIsNone(direct.preview_url)
        self.assertIsNone(tunnel.preview_url)
        direct.heartbeat = tunnel.heartbeat = 1
        tunnel.local_port = 32123
        self.assertEqual(direct.preview_url, "http://ledi.local:8877/")
        self.assertEqual(tunnel.preview_url, "http://127.0.0.1:32123/")
