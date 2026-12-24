# MemStat

**A compact memory monitor for the macOS menu bar. Apple Silicon only (M-series Macs).**

MemStat shows memory usage in the menu bar, groups related application processes, and lets you inspect or safely request termination of individual processes. It uses a native macOS menu rather than a separate window.

> **v1.3.0-beta.1** introduces in-app updates. Install the ZIP once on **each** Apple Silicon Mac, including Mac mini and MacBook Air/Pro. Preferences and updates are independent on each Mac. Intel Macs are unsupported.

## 1. Install (no Python or Terminal required)

1. Open **[GitHub Releases](https://github.com/roy8in/memstat/releases)**.
2. Select **MemStat v1.3.0-beta.1 (Apple Silicon)**. If upgrading from an older version, quit MemStat before replacing it.
3. Under **Assets**, download **`MemStat-AppleSilicon.zip`**. The `.sha256` file is an optional checksum, not the app.
4. Double-click the ZIP to extract **`MemStat.app`**.
5. Drag **`MemStat.app`** into Finder → **Applications**.
6. Open **Applications → MemStat**. Look for the memory icon and percentage at the top right of the macOS menu bar. MemStat does **not** open a Dock icon or a separate window.

### If macOS blocks the first launch

Preview builds are **not Developer ID signed or Apple-notarized**. macOS may display a warning. If you obtained the app from this repository and trust the download:

1. Try opening the app normally in **Applications**.
2. If macOS blocks it, go to **System Settings → Privacy & Security**.
3. Scroll down to the security message about **MemStat** and choose **Open Anyway**, if available.
4. Confirm that you want to open the app.

Do not disable Gatekeeper globally or run commands that strip quarantine protection. Some managed Macs disallow unnotarized apps; if the **Open Anyway** option is unavailable, follow your organization's policies. This is a preview release, and installing it is at your discretion.

### Launch automatically at login (optional)

1. Open **System Settings → General → Login Items & Extensions** (the wording may differ by macOS version).
2. Under **Open at Login**, add **MemStat.app** from **Applications**.
3. MemStat will appear in the menu bar when you sign in.

## 2. How to use

**Menu bar:** The small memory symbol and percentage show **in-use RAM / total RAM**, not a warning or a direct indication of memory pressure. The symbol is monochrome to match other macOS menu-bar items.

**Open the menu:** Click the MemStat menu-bar item to see:

| Row | Meaning |
| --- | --- |
| Memory Used | Estimated RAM in use / total RAM, shown in **GiB**. The percentage in the menu bar uses these same numbers. |
| Memory Pressure | macOS pressure state (Normal / Warning / Critical), if available. Otherwise **Unavailable**. |
| App Memory | Estimated non-purgeable anonymous RAM. |
| Available (est.) | Physical total minus Memory Used; includes reclaimable memory and is not a guarantee of allocation capacity. |
| Wired | Wired RAM plus reserved RAM when macOS exposes usable memory. |
| Compressed | Physical space occupied by the macOS memory compressor, from the same Mach statistics snapshot. **—** means the value is not available. |
| Cached Files | Estimated file-backed and purgeable RAM. |
| Swap Used | Swap space currently in use. |
| Top Applications | Groups of processes belonging to one recognized `.app` bundle. Other processes are shown individually. |

**View a process:** Open an application submenu to inspect its processes, current memory figures and PIDs. The first seven groups appear in the main menu; choose **More Applications & Processes** for additional groups. Use **Open Activity Monitor** for a complete system-wide view.

**Quit an application:** Where available, open the app submenu and choose **Quit Application…**. MemStat requests a normal application quit, after confirmation.

**Terminate a process:** Open **Application → Process → Terminate Process…**, read the confirmation, and confirm. The app checks the process PID, creation time and user account again before sending SIGTERM; it does not automatically force kill. Unsaved work in the affected application may be lost.

**Refresh:** When the menu is open, displayed values refresh periodically but the list order stays fixed to prevent moving targets. Close and reopen the menu to refresh which processes appear and their ordering.

### A note about app memory totals

Application totals sum the kernel's **physical footprint** of accessible processes, not RSS. This includes memory attributed by macOS (including relevant compressed and graphics allocations). A prefix of **≥** means some process footprints were unavailable; **—** means no measurement is available. Group totals are not unique physical RAM, cannot be added to the system total, and do not predict memory freed by quitting an app.

## 3. Update MemStat

1. Choose **About MemStat** to see the installed version. Choose **Check for Updates…** to check GitHub immediately.
2. Select **Install Update** to download the Apple Silicon ZIP, verify it, replace the app and restart. Keep MemStat running during the download. No Terminal, Python installation, GitHub account or signing key is required.
3. **Remind Me Later** defers the offer until the next check. **Skip This Version** hides that release from automatic checks. Manual checks still show it.

**Automatically Check for Updates** checks on first launch and approximately daily while running. No update installs without confirmation. Turn it off for manual checks only. **Include Beta Releases** is initially enabled for preview builds. Turn it off to receive newer stable releases only. This never downgrades the installed version.

Checks contact the public GitHub Releases API and send a versioned user agent. No memory data or process names are uploaded. The updater checks the exact release URL, byte count and GitHub API SHA-256 digest before extraction, then checks the bundle ID, version, increasing build number, Apple Silicon executable and local code signature. This relies on GitHub and repository security. A matching digest and ad-hoc signature do not authenticate the developer independently.

### If an update fails

- Keep the name **MemStat.app** in a writable **/Applications** or **~/Applications** folder. For a read-only folder, download manually and replace the old copy in Finder. No administrator password is requested by the updater.
- If GitHub is offline, rate-limited or missing a digest, retry later. A failed download or validation leaves the current app in place.
- If the replacement cannot launch, the helper attempts to restore the previous copy. If startup cannot be confirmed but a MemStat process is still running, Finder opens the staging folder. Quit MemStat before manually restoring **previous.app** as **MemStat.app**. Check Login Items after replacement.

## 4. Uninstall

1. Choose **Quit MemStat** from its menu.
2. In **System Settings → General → Login Items & Extensions**, remove MemStat from **Open at Login** if you enabled it.
3. Drag **MemStat.app** out of **Applications** and into the Trash.

## 5. Troubleshooting

| Problem | What to check |
| --- | --- |
| No menu-bar item | Confirm MemStat is running in Activity Monitor; check for hidden menu-bar items if the menu bar is crowded. There is no Dock icon. |
| macOS prevents launch | Follow the **Privacy & Security → Open Anyway** steps above, subject to your Mac's security policy. |
| Memory Pressure says `Unavailable` | The system pressure interface is undocumented and may be unavailable. RAM figures still work. `Unavailable` is not the same as `Normal`. |
| Memory or Compressed says `—` | The native VM statistics query failed or returned inconsistent data. MemStat retries automatically. |
| Application is not grouped as expected | Process grouping relies on readable executable paths, app bundles and process ancestry. Some helper processes may remain separate. |
| Terminate fails | The process may have exited, changed identity, or be protected. Reopen the menu and check Activity Monitor. |
| Numbers differ from Activity Monitor | MemStat estimates system memory using Mach VM categories. Apple does not publish Activity Monitor's exact calculation. Sampling times, OS versions, accounting categories and inaccessible processes may cause differences. |

Report reproducible issues in [GitHub Issues](https://github.com/roy8in/memstat/issues), ideally including the macOS version, MemStat version, and the exact message or screenshot. Avoid including sensitive process arguments or private data.

## 6. Build from source (developers)

Building the app is optional. **The release ZIP does not require Python.** To build from source, use an Apple Silicon Mac with Python 3.12 and the macOS command-line developer tools installed.

```bash
git clone https://github.com/roy8in/memstat.git
cd memstat
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python setup.py py2app
```

Copy **`dist/MemStat.app`** to **Applications**. This creates a local build, not a notarized distribution.

### Automated builds and releases

- Pull requests run tests and build a **native arm64** `.app` on an Apple Silicon macOS GitHub Actions runner.
- The workflow verifies that the executable is `arm64`, checks the menu-bar bundle configuration and packages **`MemStat-AppleSilicon.zip`**.
- Merging to `main` triggers the same checks and publishes the **v1.3.0-beta.1** preview release **only if the build succeeds**. For future releases increment BUILD and VERSION in version.py and update RELEASE_TAG and the release notes in the workflow. Use vX.Y.Z-beta.N for previews and vX.Y.Z without the prerelease flag for stable releases. A published version is not overwritten by later pushes.
- A passing CI build verifies packaging and imports, **not** interactive menu behavior or a successful first launch on a physical Mac. Please report any problems after installation.

## 7. Validate on a physical Mac

On each Mac, check About, manual checks and both preferences. When a newer build exists, confirm the restart and new version, then check that the other Mac remains unchanged.

Compare the menu and Activity Monitor → Memory with the model unloaded, loaded, and actively generating. Check Memory Used, App Memory, Wired, Compressed, Cached Files and Swap Used at each stage. Compare the local LLM process footprint with the Memory column. Wait for both apps to refresh before comparing; a new worker process appears after reopening the menu. A model can reserve or cache memory without using it all immediately.

## 8. Technical details and limitations

- Implementation: Python, rumps, PyObjC/AppKit, psutil, py2app.
- Supported architecture for this build: **Apple Silicon (`arm64`) only**. CI targets macOS 15 for unit tests and macOS 26 for release builds; other macOS versions require real-device validation.
- The memory-percentage metric is estimated Memory Used divided by installed physical memory. Memory Used = non-purgeable anonymous pages + wired pages (plus reserved RAM if reported) + pages physically occupied by the compressor. All page counts are converted using the OS page size. Cached memory and swap are not added to Memory Used.
- Native counters are read together with `host_statistics64(HOST_VM_INFO64)`; process footprints come from `proc_pid_rusage(RUSAGE_INFO_V0)`. No separate GPU memory amount is added to unified RAM. If the native VM query fails, MemStat displays unavailable rather than falling back to active + wired.
- This is an Activity Monitor-style estimate, not a guaranteed byte-for-byte match. The optional `hw.memsize_usable` sysctl may be unavailable and is used only to estimate reserved RAM. Available is the complement of the estimated used memory, not a direct memory-pressure metric.
- The Memory Pressure state uses an **undocumented macOS interface**, so it may show `Unavailable` on some systems.
- The app processes only processes accessible to the current account; it cannot replace Activity Monitor.
- The preview build is ad-hoc signed for native execution when built by py2app, but **not Apple Developer ID signed or notarized**.

© MemStat contributors. See repository history and GitHub Issues for changes and support.
