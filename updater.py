"""Main-thread user interaction with asynchronous release checks."""

import logging
import re
import sys
import threading
import time
from pathlib import Path

import rumps
from Foundation import NSBundle, NSUserDefaults
from PyObjCTools import AppHelper

from releases import check, install, stage
from version import VERSION

AUTO = "MemStatAutomaticChecks"
BETA = "MemStatIncludeBeta"
LAST = "MemStatLastCheck"
SKIP = "MemStatSkippedRelease"


class Updates:
    def __init__(self):
        self.defaults = NSUserDefaults.standardUserDefaults()
        self.defaults.registerDefaults_({BETA: "-beta." in VERSION,
                                         AUTO: True})
        self.app = Path(NSBundle.mainBundle().bundlePath())
        self.busy = False
        self.started = False
        self.next_check = 0

    def tick(self):
        if not self.started:
            self.started = True
            for arg in sys.argv[1:]:
                match = re.fullmatch(r"--memstat-ready=(\.memstat-\w+)", arg)
                if match:
                    try:
                        folder = self.app.parent / match[1]
                        (folder / "ready").touch(exist_ok=False)
                    except OSError:
                        logging.exception("Could not acknowledge update")
        now = time.time()
        if self.busy or now < self.next_check:
            return
        self.next_check = now + 60
        elapsed = now - self.defaults.doubleForKey_(LAST)
        if self.defaults.boolForKey_(AUTO) and not 0 <= elapsed < 86400:
            self.begin(False)

    def add_menu(self, menu):
        menu.add(rumps.MenuItem("About MemStat", callback=self.about))
        menu.add(rumps.MenuItem("Check for Updates…", callback=self.manual))
        for key, label in ((AUTO, "Automatically Check for Updates"),
                           (BETA, "Include Beta Releases")):
            item = rumps.MenuItem(label, callback=self.toggle)
            item.preference = key
            item.state = self.defaults.boolForKey_(key)
            menu.add(item)

    @staticmethod
    def about(_):
        rumps.alert("MemStat " + VERSION, "Memory monitor for Apple Silicon")

    def toggle(self, sender):
        sender.state = not sender.state
        self.defaults.setBool_forKey_(sender.state, sender.preference)

    def manual(self, _):
        if self.busy:
            rumps.alert("Update already in progress")
        else:
            self.begin(True)

    def run(self, task, done, manual):
        self.busy = True

        def worker():
            try:
                result = task()
            except Exception as error:
                logging.exception("Update failed")
                AppHelper.callAfter(self.failed, str(error), manual)
            else:
                AppHelper.callAfter(done, result)

        threading.Thread(target=worker, daemon=True).start()

    def failed(self, message, manual):
        self.busy = False
        self.next_check = time.time() + 3600
        if manual:
            rumps.alert("Update failed", message)

    def begin(self, manual):
        beta = self.defaults.boolForKey_(BETA)
        self.run(lambda: check(beta),
                 lambda result: self.offer(result, manual), manual)

    def offer(self, result, manual):
        self.defaults.setDouble_forKey_(time.time(), LAST)
        self.busy = False
        if not result:
            if manual:
                rumps.alert("MemStat " + VERSION + " is up to date.")
            return
        tag = result[0]
        if not manual and tag == self.defaults.stringForKey_(SKIP):
            return
        answer = rumps.alert(
            title=f"MemStat {tag} is available",
            message=(f"Current version: {VERSION}\n\nDownload from GitHub, "
                     "verify SHA-256 and restart MemStat?"),
            ok="Install Update", cancel="Remind Me Later",
            other="Skip This Version",
        )
        if answer == 1:
            self.run(lambda: stage(self.app, result), self.restart, True)
        elif answer == -1:
            self.defaults.setObject_forKey_(tag, SKIP)

    def restart(self, folder):
        try:
            install(self.app, folder)
        except OSError as error:
            self.failed(str(error), True)
            return
        rumps.quit_application()
