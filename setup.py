"""Build the menu-bar app with py2app."""

import os

from setuptools import setup

from version import BUILD, BUNDLE_ID, FEED, VERSION

PUBLIC_KEY = os.getenv("SPARKLE_PUBLIC_KEY")
APP = ["MemStat.py"]
OPTIONS = {
    "argv_emulation": False,
    "arch": "arm64",
    "plist": {
        "LSUIElement": True,
        "CFBundleName": "MemStat",
        "CFBundleDisplayName": "MemStat",
        "CFBundleShortVersionString": VERSION.split("-")[0],
        "CFBundleVersion": str(BUILD),
        "CFBundleIdentifier": BUNDLE_ID,
    },
    "packages": ["rumps", "psutil", "AppKit"],
    "includes": [
        "memstat_core", "updater", "version", "PyObjCTools.AppHelper",
    ],
}

if PUBLIC_KEY:
    OPTIONS["plist"].update({
        "SUFeedURL": FEED,
        "SUPublicEDKey": PUBLIC_KEY,
        "SUEnableAutomaticChecks": True,
        "SUAllowsAutomaticUpdates": False,
        "SUScheduledCheckInterval": 86400,
        "SUVerifyUpdateBeforeExtraction": True,
    })

setup(
    app=APP,
    name="MemStat",
    version=VERSION.replace("-beta.", "b"),
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
