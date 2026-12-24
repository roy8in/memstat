"""GitHub release discovery and staging for the installed arm64 bundle."""

import hashlib
import json
import os
import plistlib
import re
import shutil
import ssl
import subprocess
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

from version import BUILD, BUNDLE_ID, VERSION

REPO = "roy8in/memstat"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=100"
BASE = f"https://github.com/{REPO}/releases/download"
NAME = "MemStat-AppleSilicon.zip"
LIMIT = 200 * 1024 * 1024


def version_key(value):
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?", value)
    if not match:
        return ()
    major, minor, patch, beta = match.groups()
    return int(major), int(minor), int(patch), beta is None, int(beta or 0)


def latest(rows, beta):
    candidates = []
    for row in rows:
        tag = row["tag_name"]
        key = version_key(tag.removeprefix("v"))
        if not tag.startswith("v") or key <= version_key(VERSION):
            continue
        if row["draft"] or (not beta and (row["prerelease"] or not key[3])):
            continue
        for asset in row["assets"]:
            if asset["name"] == NAME and asset["state"] == "uploaded":
                candidates.append((key, tag, asset))
    if not candidates:
        return None
    _, tag, asset = max(candidates, key=lambda item: item[0])
    digest = asset.get("digest") or ""
    if not re.fullmatch("sha256:[a-f0-9]{64}", digest):
        raise ValueError("No valid GitHub SHA-256 digest. Install cancelled.")
    if not 0 < asset["size"] <= LIMIT:
        raise ValueError("Unexpected archive size.")
    url = f"{BASE}/{tag}/{NAME}"
    if asset["browser_download_url"] != url:
        raise ValueError("Unexpected release URL.")
    return tag, url, digest[7:], asset["size"]


def fetch(url):
    context = ssl.create_default_context(cafile="/etc/ssl/cert.pem")
    request = Request(url, headers={"User-Agent": "MemStat/" + VERSION})
    return urlopen(request, timeout=30, context=context)


def check(beta):
    with fetch(API) as response:
        return latest(json.loads(response.read(4_194_304)), beta)


def download(response, archive, digest, size):
    checksum = hashlib.sha256()
    with archive.open("xb") as output:
        while chunk := response.read(1024 * 256):
            size -= len(chunk)
            if size < 0:
                raise ValueError("Oversized download.")
            checksum.update(chunk)
            output.write(chunk)
    if size or checksum.hexdigest() != digest:
        raise ValueError("Incomplete download or SHA-256 mismatch.")


def validate(app, tag):
    contents = app / "Contents"
    with (contents / "Info.plist").open("rb") as file:
        info = plistlib.load(file)
    if (app.is_symlink() or info["CFBundleIdentifier"] != BUNDLE_ID
            or info["CFBundleExecutable"] != "MemStat"
            or info["MemStatVersion"] != tag[1:]
            or int(info["CFBundleVersion"]) <= BUILD):
        raise ValueError("Unexpected application identity or build.")
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict",
                    str(app)], check=True)
    executable = contents / "MacOS" / "MemStat"
    with executable.open("rb") as file:
        if file.read(8) != bytes.fromhex("cffaedfe0c000001"):
            raise ValueError("Expected an arm64 executable.")


def stage(app, release):
    tag, url, digest, size = release
    if (app.name != "MemStat.app" or app.is_symlink()
            or app.parent not in (Path("/Applications"),
                                  Path.home() / "Applications")
            or not os.access(app.parent, os.W_OK)):
        raise PermissionError("Install MemStat.app in a writable Applications "
                              "folder or update manually from GitHub.")
    folder = Path(tempfile.mkdtemp(dir=app.parent, prefix=".memstat-"))
    try:
        archive = folder / NAME
        with fetch(url) as response:
            download(response, archive, digest, size)
        unpacked = folder / "new"
        subprocess.run(["/usr/bin/ditto", "-x", "-k", str(archive),
                        str(unpacked)], check=True)
        validate(unpacked / app.name, tag)
        return folder
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


# Run independently of the outgoing Python interpreter. Keep the previous
# bundle until Launch Services accepts the replacement and it reports ready.
INSTALL = r"""
set -eu
pid=$1
app=$2
work=$3
i=0
while kill -0 "$pid" 2>/dev/null; do
    i=$((i+1))
    if [ "$i" -gt 30 ]; then exit 1; fi
    sleep 1
done
mv "$app" "$work/previous.app"
if mv "$work/new/MemStat.app" "$app"; then
    if /usr/bin/open -n "$app" --args "--memstat-ready=${work##*/}"; then
        i=0
        while [ "$i" -lt 45 ]; do
            if [ -f "$work/ready" ]; then
                rm -rf "$work"
                exit 0
            fi
            sleep 1
            i=$((i+1))
        done
        if /usr/bin/pgrep -x MemStat >/dev/null; then
            /usr/bin/open "$work"
            exit 1
        fi
    fi
    mv "$app" "$work/failed.app"
fi
mv "$work/previous.app" "$app"
/usr/bin/open "$app"
/usr/bin/osascript -e 'display alert "MemStat restored the previous version."'
"""


def install(app, folder):
    subprocess.Popen(
        ["/bin/sh", "-c", INSTALL, "memstat-update", str(os.getpid()),
         str(app), str(folder)],
        start_new_session=True, cwd="/", stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
