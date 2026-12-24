"""Build the menu-bar app with py2app."""

from setuptools import setup

from version import BUILD, BUNDLE_ID, VERSION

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
        "MemStatVersion": VERSION,
    },
    "packages": ["rumps", "psutil", "AppKit"],
    "includes": [
        "memstat_core", "updater", "releases", "version",
        "PyObjCTools.AppHelper",
    ],
}

setup(
    app=APP,
    name="MemStat",
    version=VERSION.replace("-beta.", "b"),
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
