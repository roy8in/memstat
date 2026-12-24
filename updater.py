"""Bridge the status item to Sparkle on the main Cocoa thread."""

import logging

import objc
import rumps
from Foundation import NSBundle, NSSet, NSObject, NSUserDefaults

from version import VERSION

BETA_KEY = "MemStatIncludeBeta"


class MemStatChannels(NSObject):
    def allowedChannelsForUpdater_(self, updater):
        if NSUserDefaults.standardUserDefaults().boolForKey_(BETA_KEY):
            return NSSet.setWithObject_("beta")
        return NSSet.set()


class Updates:
    def __init__(self):
        self.controller = None
        self.defaults = NSUserDefaults.standardUserDefaults()
        self.defaults.registerDefaults_({BETA_KEY: "-beta." in VERSION})
        self.channels = MemStatChannels.alloc().init()

    def start(self):
        bundle = NSBundle.mainBundle()
        if not bundle.objectForInfoDictionaryKey_("SUPublicEDKey"):
            return
        path = bundle.privateFrameworksPath() + "/Sparkle.framework"
        framework = NSBundle.bundleWithPath_(path)
        if not framework or not framework.load():
            raise RuntimeError("Unable to load the Sparkle framework")
        cls = objc.lookUpClass("SPUStandardUpdaterController")
        create = cls.alloc().initWithStartingUpdater_updaterDelegate_userDriverDelegate_  # noqa: E501
        self.controller = create(True, self.channels, None)
        if not self.controller:
            raise RuntimeError("Sparkle initialization failed")

    def initialize(self):
        try:
            self.start()
        except Exception:
            logging.exception("Could not start update checks")

    def add_menu(self, menu):
        menu.add(rumps.MenuItem("About MemStat", callback=self.about))
        menu.add(rumps.MenuItem("Check for Updates…", callback=self.check))
        if self.controller:
            auto = rumps.MenuItem("Automatically Check for Updates",
                                  callback=self.toggle_auto)
            auto.state = self.controller.updater().automaticallyChecksForUpdates()  # noqa: E501
            menu.add(auto)
            beta = rumps.MenuItem("Include Beta Releases",
                                  callback=self.toggle_beta)
            beta.state = self.defaults.boolForKey_(BETA_KEY)
            menu.add(beta)

    @staticmethod
    def about(_):
        rumps.alert("MemStat " + VERSION, "Memory monitor for Apple Silicon")

    def check(self, _):
        if self.controller:
            self.controller.checkForUpdates_(None)
        else:
            rumps.alert("Updates unavailable",
                        "Install the official build from GitHub Releases.")

    def toggle_auto(self, sender):
        updater = self.controller.updater()
        updater.setAutomaticallyChecksForUpdates_(not sender.state)
        sender.state = updater.automaticallyChecksForUpdates()

    def toggle_beta(self, sender):
        self.defaults.setBool_forKey_(not sender.state, BETA_KEY)
        sender.state = self.defaults.boolForKey_(BETA_KEY)
