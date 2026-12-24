"""Check release channel and continuity rules."""

import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from appcast import S, append_release
from version import BUILD


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.feed = ET.fromstring("<rss><channel/></rss>")
        append_release(self.feed, "key", "signature", 123)

    def test_enclosure(self):
        item = self.feed.find("channel/item")
        archive = item.find("enclosure")
        self.assertEqual(archive.get(S + "edSignature"), "signature")
        self.assertEqual(archive.get("length"), "123")
        self.assertTrue(archive.get("url").endswith("AppleSilicon.zip"))

    def test_no_downgrade_or_duplicate(self):
        for build in (BUILD - 1, BUILD):
            with patch("appcast.BUILD", build), self.assertRaises(ValueError):
                append_release(self.feed, "key", "signature", 123)

    @patch("appcast.BUILD", BUILD + 1)
    def test_no_key_change(self):
        with self.assertRaises(ValueError):
            append_release(self.feed, "other", "signature", 123)

    def test_channels(self):
        for n, version in enumerate(("2.0.0-beta.1", "2.0.0"), 1):
            with patch("appcast.BUILD", BUILD + n), (
                patch("appcast.VERSION", version)
            ):
                append_release(self.feed, "key", "sig", 10)
        items = self.feed.findall("channel/item")
        self.assertIsNone(items[0].find(S + "channel"))
        self.assertEqual(items[1].findtext(S + "channel"), "beta")
