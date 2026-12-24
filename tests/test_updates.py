"""Release selection, validation, installation and recovery tests."""

import hashlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from releases import BASE, INSTALL, NAME, download, latest, version_key


def row(version):
    return {
        "tag_name": "v" + version,
        "draft": False,
        "prerelease": "beta" in version,
        "assets": [{
            "name": NAME, "size": 3, "state": "uploaded",
            "digest": "sha256:" + hashlib.sha256(b"abc").hexdigest(),
            "browser_download_url": f"{BASE}/v{version}/{NAME}",
        }],
    }


@patch("releases.VERSION", "1.3.0-beta.1")
class ReleaseTests(unittest.TestCase):
    def test_version(self):
        self.assertGreater(version_key("1.3.0"), version_key("1.3.0-beta.9"))
        self.assertGreater(version_key("1.10.0"), version_key("1.9.0"))
        self.assertEqual(version_key("1.3.0-rc"), ())

    def test_channels(self):
        rows = [row("1.4.0-beta.2"), row("1.3.0"), row("1.5.0")]
        rows[-1]["draft"] = True
        self.assertEqual(latest(rows, True)[0], "v1.4.0-beta.2")
        self.assertEqual(latest(rows, False)[0], "v1.3.0")

    def test_no_downgrade(self):
        rows = [row("1.3.0-beta.1"), row("1.2.0"), row("bad")]
        self.assertIsNone(latest(rows, True))

    def test_invalid_asset(self):
        for field, value in (("digest", None), ("size", -1),
                             ("browser_download_url", "https://example.org")):
            release = row("1.4.0")
            release["assets"][0][field] = value
            with self.assertRaises(ValueError):
                latest([release], True)

    def test_download(self):
        _, _, digest, size = latest([row("1.4.0")], True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            download(io.BytesIO(b"abc"), path / "ok", digest, size)
            for data in (b"abcx", b"ab", b"abd"):
                with self.assertRaises(ValueError):
                    download(io.BytesIO(data), path / data.hex(), digest, size)


class InstallerTests(unittest.TestCase):
    def simulate(self, success):
        with tempfile.TemporaryDirectory(prefix="mac test ") as root:
            work = Path(root) / ".memstat-test"
            app = Path(root) / "MemStat.app"
            app.mkdir()
            (app / "old").touch()
            new = work / "new" / app.name
            new.mkdir(parents=True)
            (new / "updated").touch()
            launch = 'touch "$work/ready" #' if success else 'false #'
            script = INSTALL.replace('/usr/bin/open -n "$app" --args '
                                     '"--memstat-ready=${work##*/}"',
                                     launch.rstrip(" #"))
            script = script.replace("/usr/bin/open", "true")
            script = script.replace("/usr/bin/osascript", "true")
            subprocess.run(["/bin/sh", "-c", script, "test", "99999999",
                            str(app), str(work)], check=True, timeout=10)
            self.assertTrue((app / ("updated" if success else "old")).exists())
            self.assertEqual(work.exists(), not success)

    def test_relaunch(self):
        self.simulate(True)

    def test_rollback(self):
        self.simulate(False)
