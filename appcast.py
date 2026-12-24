"""Publish only verified, strictly increasing Sparkle builds."""

import base64
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from version import BUILD, VERSION

NS = "http://www.andymatuschak.org/xml-namespaces/sparkle"
S = "{" + NS + "}"
ET.register_namespace("sparkle", NS)
ZIP = "MemStat-AppleSilicon.zip"
ROOT = "https://github.com/roy8in/memstat/releases/download"


def append_release(feed, key, signature, length):
    channel = feed.find("channel")
    previous = channel.findtext(S + "signingKey")
    if previous and previous != key:
        raise ValueError("Signing key changed")
    if not previous:
        ET.SubElement(channel, S + "signingKey").text = key
    for item in channel.findall("item"):
        if int(item.findtext(S + "version")) >= BUILD:
            raise ValueError("Increase BUILD before publishing")
    item = ET.Element("item")
    channel.insert(0, item)
    ET.SubElement(item, "title").text = "MemStat " + VERSION
    ET.SubElement(item, S + "version").text = str(BUILD)
    ET.SubElement(item, S + "shortVersionString").text = VERSION
    if "-beta." in VERSION:
        ET.SubElement(item, S + "channel").text = "beta"
    ET.SubElement(item, "enclosure", {
        "url": f"{ROOT}/v{VERSION}/{ZIP}",
        "type": "application/octet-stream",
        "length": str(length),
        S + "edSignature": signature,
    })


def main():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PublicKey,
    )

    key, path = sys.argv[1:]
    archive = Path(ZIP).read_bytes()
    sig = sys.stdin.read().strip()
    public = Ed25519PublicKey.from_public_bytes(base64.b64decode(key))
    public.verify(base64.b64decode(sig, validate=True), archive)
    feed = ET.parse(path)
    append_release(feed, key, sig, len(archive))
    ET.indent(feed)
    feed.write(path, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    main()
