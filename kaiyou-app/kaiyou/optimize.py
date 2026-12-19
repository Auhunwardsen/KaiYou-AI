"""
/optimize - evidence-based PC optimization for KaiYou.

Rules this module follows:
  * Only recommends tweaks with published, measurable evidence (sources listed with each tip).
  * Checks your actual PC first, so it only suggests what applies to you.
  * Read-only by default. The only things it can change itself are safe, reversible Windows
    settings (power plan, Game Mode) and only with "/optimize apply yes".
  * BIOS settings (XMP/EXPO, Resizable BAR) and security trade-offs are explained, never forced.
  * Calls out popular "tweaks" that have no evidence or are harmful.

Contract (same as pctools): COMMANDS dict + run(name, args) -> {"text", "needs_confirm", "confirm_cmd"}
"""
import os
import re
import shutil
import subprocess
import sys

from kaiyou.replies import reply as _r

IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0

COMMANDS = {
    "optimize": {"usage": "/optimize [gaming|music|apply|debloat|chrome|watch|undo|myths] [yes]",
                 "desc": "Scan your PC and suggest tweaks that are proven by benchmarks", "group": "PC"},
    "doctor": {"usage": "/doctor [repair [yes]]",
               "desc": "Find problems: crashes, blue screens, failing drives, broken drivers, pending restarts", "group": "PC"},
}

# --------------------------------------------------------------- evidence library
EVIDENCE = {
    "xmp": {
        "title": "Turn on XMP/EXPO (run RAM at its rated speed)",
        "proof": "Motherboards boot RAM at safe JEDEC default speeds; XMP/EXPO enables the kit's rated speed "
                 "and timings. Your DDR5-6000 kit may be running far slower until it is enabled.",
        "how": "Reboot > press Del/F2 for BIOS > enable XMP (Intel) / EXPO (AMD), Profile 1 > save & exit. "
               "If the PC won't boot, it resets automatically after a few tries, or clear CMOS.",
        "undo": "Set the memory profile back to Auto/Disabled in BIOS.",
        "sources": ["https://www.msi.com/blog/how-to-speed-up-your-ram-with-overclocking-the-ultimate-guide-to-enabling-xmp-and-expo",
                    "https://www.corsair.com/de/en/explorer/diy-builder/memory/how-to-enable-xmpexpo-in-bios/"],
        "impact": "High (free performance you already paid for)",
    },
    "rebar": {
        "title": "Turn on Resizable BAR",
        "proof": "TechPowerUp tested RTX 3090/3080/3070/3060 Ti in 22 games: about 2-4% faster on average in "
                 "supported games, up to ~20% in some titles (Gears 5). TechSpot measured ~3% average on an RTX 3080.",
        "how": "BIOS: enable 'Above 4G Decoding' and 'Re-Size BAR Support' (CSM must be off). RTX 30 cards may need "
               "a VBIOS update from the card maker. Check in NVIDIA Control Panel > System Information.",
        "undo": "Disable Re-Size BAR in BIOS.",
        "sources": ["https://www.techpowerup.com/review/nvidia-pci-express-resizable-bar-performance-test/single-page.html",
                    "https://www.techspot.com/review/2234-nvidia-resizable-bar/"],
        "impact": "Small to medium, game dependent",
    },
    "hvci": {
        "title": "Memory Integrity / Virtual Machine Platform (gaming-only trade-off)",
        "proof": "Microsoft's own support article says Memory Integrity (HVCI) and the Virtual Machine Platform can "
                 "reduce gaming performance in some configurations, and that turning them off makes the PC more "
                 "vulnerable. Microsoft suggests turning them back on after gaming.",
        "how": "Windows Security > Device security > Core isolation > Memory integrity. VMP: 'Turn Windows features "
               "on or off' > Virtual Machine Platform (needed for WSL/Android apps - leave on if you use them).",
        "undo": "Turn the toggles back on and restart.",
        "sources": ["https://support.microsoft.com/en-us/topic/a255f612-2949-4373-a566-ff6f3f474613"],
        "impact": "Small to medium, security cost - your call",
    },
    "disk": {
        "title": "Keep 15-20% free on your SSDs",
        "proof": "SSD write speed drops as free space shrinks (less room for garbage collection and SLC cache). "
                 "LTT Labs (2026) found game FPS barely changes on a full SSD, but writes, updates and installs suffer.",
        "how": "Use /big to find space hogs and /clean to clear temp files. Move old projects/samples to another drive.",
        "undo": "-",
        "sources": ["https://www.lttlabs.com/articles/2026/10/01/full-ssds",
                    "https://www.howtogeek.com/165542/why-solid-state-drives-slow-down-as-you-fill-them-up/"],
        "impact": "Medium for writing/recording/rendering, low for game FPS",
    },
    "latency": {
        "title": "Check real-time audio latency (pops/clicks in FL Studio)",
        "proof": "Windows is not a real-time OS; long driver DPC/ISR routines cause dropouts. LatencyMon's rule: "
                 "under 2000 us is suitable for real-time audio, 2000-4000 us doubtful, over 4000 us unsuitable. "
                 "Hard page faults in audio apps are a common cause of clicks.",
        "how": "Install LatencyMon (free), click Play, use FL for 10-15 min, read the report. Update the flagged "
               "driver (often network/Wi-Fi, GPU or USB). Use FL Studio ASIO or your interface's ASIO driver.",
        "undo": "-",
        "sources": ["https://www.resplendence.com/latencymon_using",
                    "https://support.focusrite.com/hc/en-gb/articles/208360865"],
        "impact": "High if you hear crackles, none otherwise",
    },
    "power": {
        "title": "Use a performance power plan while working or gaming",
        "proof": "Balanced lets the CPU drop to low clocks between bursts. On one desktop test PC (i7-13700K) the measurable gain was small "
                 "and not proven by a study - treat it as optional. It is free and fully reversible.",
        "how": "/optimize apply yes switches to High performance. /power balanced switches back.",
        "undo": "/power balanced yes",
        "sources": [],
        "impact": "Small, reversible",
    },
    "startup": {
        "title": "Trim startup apps",
        "proof": "Every startup app costs boot time and background RAM/CPU. Task Manager rates each app's startup impact.",
        "how": "Task Manager > Startup apps > Disable anything you don't need at login (launchers, updaters). "
               "/startup lists them.",
        "undo": "Re-enable in the same place.",
        "sources": [],
        "impact": "Medium for boot time and idle RAM",
    },
    "gamemode": {
        "title": "Leave Game Mode on",
        "proof": "Game Mode is a built-in Windows setting that is on by default. There is no benchmark evidence "
                 "that turning it off helps, so KaiYou only makes sure it is on.",
        "how": "Settings > Gaming > Game Mode: On (or /optimize apply yes).",
        "undo": "Same toggle.",
        "sources": [],
        "impact": "Small, reversible",
    },
}

MYTHS = [
    ("Registry cleaners", "Microsoft does not support them and warns they can cause crashes and unrecoverable problems. "
                          "No measurable speed benefit.", "https://support.microsoft.com/kb/2563254"),
    ("'RAM booster/cleaner' apps", "Windows already uses free RAM as cache on purpose; forcing it empty makes apps reload from disk.", None),
    ("Disabling the page file", "Can crash apps that need commit memory and causes hard errors; FL Studio plugins can fail. Keep it on (system managed).", None),
    ("Defragmenting an SSD", "Pointless and adds wear. Windows' 'Optimize Drives' already sends TRIM to SSDs - leave it on its schedule.", None),
    ("Random 'gaming tweak' .bat/.reg packs", "Often disable security or updates with no benchmark proof. KaiYou won't run them.", None),
]


# --------------------------------------------------------------- probes (read-only)
def _ps(cmd, timeout=12):
    if not IS_WIN:
        return ""
    try:
        return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                              text=True, timeout=timeout, creationflags=NO_WINDOW).stdout.strip()
    except Exception:
        return ""


def _run(args, timeout=10):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW).stdout
    except Exception:
        return ""


def _reg(root, path, name):
    if not IS_WIN:
        return None
    try:
        import winreg
        with winreg.OpenKey(getattr(winreg, root), path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except Exception:
        return None


def probe_ram():
    out = _ps("Get-CimInstance Win32_PhysicalMemory | ForEach-Object { \"$($_.Speed),$($_.ConfiguredClockSpeed),$($_.Capacity)\" }")
    rated, configured = [], []
    for line in out.splitlines():
        parts = line.split(",")
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            rated.append(int(parts[0]))
            configured.append(int(parts[1]))
    if not rated:
        return None
    return {"rated": max(rated), "configured": min(configured), "sticks": len(rated)}


def probe_rebar():
    if not shutil.which("nvidia-smi"):
        return None
    out = _run(["nvidia-smi", "-q", "-d", "MEMORY"])
    m = re.search(r"BAR1 Memory Usage\s*\n\s*Total\s*:\s*(\d+)\s*MiB", out)
    if not m:
        return None
    return {"bar1_mib": int(m.group(1)), "enabled": int(m.group(1)) > 256}


def probe_hvci():
    v = _reg("HKEY_LOCAL_MACHINE", r"SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity", "Enabled")
    return None if v is None else bool(v)


def probe_power():
    out = _run(["powercfg", "/getactivescheme"]) if IS_WIN else ""
    m = re.search(r"\((.+?)\)\s*$", out.strip())
    return m.group(1) if m else (out.strip() or None)


def probe_gamemode():
    v = _reg("HKEY_CURRENT_USER", r"Software\Microsoft\GameBar", "AutoGameModeEnabled")
    return True if v is None else bool(v)  # default is on when the value is missing


def probe_disks():
    res = []
    letters = [f"{c}:\\" for c in "CDEFGHIJ"] if IS_WIN else ["/"]
    for root in letters:
        try:
            if os.path.exists(root):
                u = shutil.disk_usage(root)
                res.append((root, u.total, u.free))
        except Exception:
            pass
    return res


def probe_startup_count():
    if not IS_WIN:
        return None
    n = 0
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                    n += winreg.QueryInfoKey(k)[1]
            except OSError:
                pass
    except Exception:
        return None
    for folder in [os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")]:
        try:
            n += len([f for f in os.listdir(folder) if not f.lower().endswith(".ini")])
        except Exception:
            pass
    return n


# --------------------------------------------------------------- report
def _tip(key, status, detail=""):
    e = EVIDENCE[key]
    src = "\n".join(f"  - {s}" for s in e["sources"]) or "  - Built-in Windows setting; low risk and reversible (no benchmark claim)."
    return (f"### {status} {e['title']}\n{detail}\n**Evidence:** {e['proof']}\n**How:** {e['how']}\n"
            f"**Undo:** {e['undo']}  |  **Impact:** {e['impact']}\n**Sources:**\n{src}\n")


def scan(focus=""):
    gaming = focus in ("", "gaming")
    music = focus in ("", "music")
    todo, ok = [], []

    ram = probe_ram()
    if ram:
        if ram["configured"] and ram["configured"] < ram["rated"] * 0.95:
            todo.append(_tip("xmp", "[DO]", f"Your RAM is rated {ram['rated']} MT/s but running at {ram['configured']} MT/s."))
        else:
            ok.append(f"RAM runs at its rated speed ({ram['configured']} MT/s) - XMP/EXPO looks enabled.")
    else:
        todo.append(_tip("xmp", "[CHECK]", "Couldn't read RAM speed here. In Task Manager > Performance > Memory, "
                                           "'Speed' should match your kit (DDR5-6000 = 6000 MT/s)."))

    if gaming:
        rb = probe_rebar()
        if rb is None:
            todo.append(_tip("rebar", "[CHECK]", "Couldn't read Resizable BAR status (needs nvidia-smi)."))
        elif rb["enabled"]:
            ok.append(f"Resizable BAR is ON (BAR1 = {rb['bar1_mib']} MiB).")
        else:
            todo.append(_tip("rebar", "[DO]", f"Resizable BAR looks OFF (BAR1 = {rb['bar1_mib']} MiB; ON shows your full VRAM)."))
        hv = probe_hvci()
        if hv:
            todo.append(_tip("hvci", "[OPTIONAL]", "Memory Integrity is ON. Only consider this if you game competitively; "
                                                   "it's a security vs speed trade-off."))
        elif hv is False:
            ok.append("Memory Integrity is off (faster for games, less protected - turn on if you don't need the frames).")
        if not probe_gamemode():
            todo.append(_tip("gamemode", "[DO]", "Game Mode is OFF."))
        else:
            ok.append("Game Mode is on.")

    pw = probe_power()
    if pw and not re.search(r"high|ultimate|performance", pw, re.I):
        todo.append(_tip("power", "[OPTIONAL]", f"Current plan: {pw}."))
    elif pw:
        ok.append(f"Power plan: {pw}.")

    for root, total, free in probe_disks():
        pct = free / total * 100 if total else 100
        if pct < 15:
            todo.append(_tip("disk", "[DO]", f"{root} has only {pct:.0f}% free ({free / 1e9:.0f} GB of {total / 1e9:.0f} GB)."))
        elif total:
            ok.append(f"{root} {pct:.0f}% free.")

    n = probe_startup_count()
    if n is not None and n > 8:
        todo.append(_tip("startup", "[DO]", f"{n} programs start with Windows."))
    elif n is not None:
        ok.append(f"{n} startup programs - fine.")

    if music:
        todo.append(_tip("latency", "[IF CRACKLES]", "Run this only if FL Studio pops/clicks."))

    head = "## PC optimization scan\n" + ("Focus: " + focus + "\n" if focus else "") + \
        "Only tweaks with published benchmarks or official documentation are listed.\n\n"
    body = ("\n".join(todo) if todo else "Nothing important to fix - nice setup.\n")
    good = "\n**Already good:**\n" + "\n".join(f"- {x}" for x in ok) if ok else ""
    tail = ("\n\n**Next:** `/optimize apply` (power plan, Game Mode) - `/optimize debloat` (remove Windows bloat + ads) - "
            "`/optimize chrome` (browser check) - `/optimize myths` (tweaks that don't work).")
    return head + body + good + tail


def apply(confirm):
    actions = []
    pw = probe_power()
    if pw is not None and not re.search(r"high|ultimate|performance", pw or "", re.I):
        actions.append(("Switch power plan to High performance", ["powercfg", "/setactive", "SCHEME_MIN"]))
    if IS_WIN and not probe_gamemode():
        actions.append(("Turn Game Mode on", "gamemode"))
    if not actions:
        return {"text": "Nothing safe to change automatically - everything KaiYou can toggle is already set.",
                "needs_confirm": False, "confirm_cmd": None}
    if not confirm:
        lst = "\n".join(f"- {a}" for a, _ in actions)
        return {"text": f"These reversible changes will be made:\n{lst}\n\nBIOS changes (XMP, Resizable BAR) "
                        "can't be done from Windows - see /optimize for steps.",
                "needs_confirm": True, "confirm_cmd": "/optimize apply yes"}
    from kaiyou import journal
    done = []
    for label, act in actions:
        try:
            if act == "gamemode":
                import winreg
                old = _reg("HKEY_CURRENT_USER", r"Software\Microsoft\GameBar", "AutoGameModeEnabled")
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar") as k:
                    winreg.SetValueEx(k, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1)
                journal.record("optimize", "Turned Game Mode on", {"type": "registry", "hive": "HKCU",
                               "path": r"Software\Microsoft\GameBar", "name": "AutoGameModeEnabled", "old": old})
            else:
                cur = _run(["powercfg", "/getactivescheme"])
                m = re.search(r"([0-9a-fA-F-]{36})", cur)
                subprocess.run(act, capture_output=True, timeout=10, creationflags=NO_WINDOW)
                if m:
                    journal.record("optimize", f"Power plan -> High performance (was {pw})",
                                   {"type": "command", "cmd": ["powercfg", "/setactive", m.group(1)]})
            done.append(f"- Done: {label}")
        except Exception as e:
            done.append(f"- Failed: {label} ({e})")
    return {"text": "\n".join(done) + "\n\nUndo any of this with `/revert` (see `/changes`).",
            "needs_confirm": False, "confirm_cmd": None}


def myths():
    lines = ["## Popular tweaks that don't work (or hurt)"]
    for name, why, src in MYTHS:
        lines.append(f"- **{name}** - {why}" + (f" ({src})" if src else ""))
    return "\n".join(lines)


# --------------------------------------------------------------- Windows debloat (safe list, reversible)
# Consumer apps that are safe to remove per-user and can be reinstalled from the Microsoft Store.
# Never touched: Store, Xbox/Game Bar (you game), Photos, Calculator, Notepad, Paint, Terminal, Edge/WebView,
# frameworks (VCLibs, .NET, UI.Xaml), codecs/extensions, Phone Link, Media Player, Snipping Tool.
DEBLOAT_SAFE = {
    "Microsoft.BingNews": "News", "Microsoft.BingWeather": "Weather", "Microsoft.GetHelp": "Get Help",
    "Microsoft.Getstarted": "Tips", "Microsoft.MicrosoftSolitaireCollection": "Solitaire",
    "Microsoft.People": "People", "Microsoft.WindowsFeedbackHub": "Feedback Hub", "Clipchamp.Clipchamp": "Clipchamp",
    "Microsoft.MicrosoftOfficeHub": "Office hub (ads for Microsoft 365)", "Microsoft.PowerAutomateDesktop": "Power Automate",
    "MicrosoftTeams": "Teams (personal)", "MSTeams": "Teams (personal)", "Microsoft.549981C3F5F10": "Cortana",
    "Microsoft.WindowsMaps": "Maps", "Microsoft.Windows.DevHome": "Dev Home", "Microsoft.MixedReality.Portal": "Mixed Reality Portal",
    "Microsoft.BingSearch": "Bing Search app", "Microsoft.Todos": "Microsoft To Do", "Microsoft.MicrosoftStickyNotes": "Sticky Notes",
    "Microsoft.WindowsAlarms": "Clock/Alarms", "Microsoft.OutlookForWindows": "New Outlook (if you don't use it)",
}
# Promoted third-party installs: shown, never removed unless named explicitly.
DEBLOAT_ASK = ["king.com", "Disney", "SpotifyAB", "Facebook", "Instagram", "TikTok", "AmazonVideo", "BytedancePte",
               "Clipchamp", "LinkedIn", "Netflix"]

# Ads / suggestions / silent promo installs - documented per-user switches (HKCU), fully reversible.
CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
ADS_VALUES = {
    "SilentInstalledAppsEnabled": "Silent install of promoted apps",
    "SystemPaneSuggestionsEnabled": "Suggestions in Start",
    "SoftLandingEnabled": "Tips and suggestions notifications",
    "SubscribedContent-338388Enabled": "Start menu suggestions",
    "SubscribedContent-338389Enabled": "Tips, tricks and suggestions",
    "SubscribedContent-353694Enabled": "Suggested content in Settings",
    "SubscribedContent-353696Enabled": "Suggested content in Settings (2)",
}
BACKUP = os.path.join(os.environ.get("KAIYOU_HOME", os.path.join(os.path.expanduser("~"), "KaiYou")), "data", "optimize_backup.json")


def _appx_list():
    out = _ps("Get-AppxPackage | ForEach-Object { \"$($_.Name)|$($_.PackageFullName)|$($_.NonRemovable)\" }", timeout=30)
    pk = []
    for line in out.splitlines():
        p = line.split("|")
        if len(p) == 3:
            pk.append({"name": p[0], "full": p[1], "nonremovable": p[2].strip().lower() == "true"})
    return pk


def _save_backup(section, data):
    import json
    os.makedirs(os.path.dirname(BACKUP), exist_ok=True)
    try:
        with open(BACKUP, encoding="utf-8") as f:
            all_ = json.load(f)
    except Exception:
        all_ = {}
    all_.setdefault(section, {}).update(data)
    with open(BACKUP, "w", encoding="utf-8") as f:
        json.dump(all_, f, indent=2)


def debloat(args, confirm):
    if not IS_WIN:
        return _r("Debloat only works on Windows.")
    words = args.split()
    explicit = [w for w in words if w not in ("debloat", "yes", "remove")]
    pk = _appx_list()
    if not pk:
        return _r("Couldn't list apps (PowerShell Get-AppxPackage failed).")
    safe = [p for p in pk if p["name"] in DEBLOAT_SAFE and not p["nonremovable"]]
    promo = [p for p in pk if any(p["name"].startswith(x) or x in p["name"] for x in DEBLOAT_ASK)
             and p["name"] not in DEBLOAT_SAFE]
    targets = [p for p in pk if p["name"] in explicit] if explicit else safe
    ads_on = []
    for v, label in ADS_VALUES.items():
        cur = _reg("HKEY_CURRENT_USER", CDM, v)
        if cur is None or cur == 1:
            ads_on.append((v, label, cur))

    if not confirm:
        lines = ["## Windows debloat preview",
                 "Removes consumer apps for **your account only** (reinstall any of them from the Microsoft Store) "
                 "and turns off Windows ads/suggestions. Nothing system-critical, no Xbox/Game Bar, no Store.",
                 "**Honest expectation:** debloating frees storage and stops promo apps and background tasks - it "
                 "won't add FPS. Guides warn never to pipe every app into Remove-AppxPackage; KaiYou removes one "
                 "named app at a time from a vetted list.", ""]
        if targets:
            lines.append("**Will remove:**")
            lines += [f"- {DEBLOAT_SAFE.get(p['name'], p['name'])} (`{p['name']}`)" for p in targets]
        else:
            lines.append("No bloat apps from the safe list are installed.")
        if promo and not explicit:
            lines.append("\n**Promoted apps found (kept unless you name them):** " +
                         ", ".join(f"`{p['name']}`" for p in promo) +
                         "\nRemove one with: `/optimize debloat <Name> yes`")
        if ads_on and not explicit:
            lines.append("\n**Will turn off:** " + ", ".join(l for _, l, _ in ads_on))
        lines.append("\nUndo the ad settings any time with `/optimize undo yes`.")
        lines.append("Sources: https://helpdeskgeek.com/remove-pre-installed-windows-11-apps-powershell/ , "
                     "https://www.pdq.com/blog/how-to-remove-bloatware/")
        if not targets and not ads_on:
            return _r("\n".join(lines))
        return {"text": "\n".join(lines), "needs_confirm": True,
                "confirm_cmd": "/optimize debloat " + (" ".join(explicit) + " " if explicit else "") + "yes"}

    from kaiyou import journal
    done, removed = [], []
    for p in targets:
        out = _ps(f"Remove-AppxPackage -Package '{p['full']}' -ErrorAction Stop; 'ok'", timeout=90)
        done.append(("Removed " if "ok" in out else "Could not remove ") + DEBLOAT_SAFE.get(p["name"], p["name"]))
        if "ok" in out:
            removed.append(DEBLOAT_SAFE.get(p["name"], p["name"]))
    if removed:
        journal.record("debloat", "Removed apps: " + ", ".join(removed), {"type": "appx", "names": removed})
    if ads_on and not explicit:
        import winreg
        _save_backup("ads", {v: cur for v, _, cur in ads_on})
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CDM) as k:
            for v, label, cur in ads_on:
                winreg.SetValueEx(k, v, 0, winreg.REG_DWORD, 0)
                journal.record("debloat", f"Turned off Windows {label}", {"type": "registry", "hive": "HKCU",
                               "path": CDM, "name": v, "old": cur})
                done.append(f"Turned off: {label}")
    return _r("\n".join(f"- {d}" for d in done) + "\n\nSign out and back in for Start menu changes to show. "
              "Undo with `/revert` (see `/changes`).")


def undo(confirm):
    import json
    try:
        with open(BACKUP, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return _r("Nothing to undo.")
    ads = data.get("ads", {})
    if not ads:
        return _r("Nothing to undo. (Removed apps come back from the Microsoft Store.)")
    if not confirm:
        return {"text": "Will restore these Windows suggestion settings: " + ", ".join(ADS_VALUES.get(v, v) for v in ads),
                "needs_confirm": True, "confirm_cmd": "/optimize undo yes"}
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CDM) as k:
        for v, old in ads.items():
            if old is None:
                try:
                    winreg.DeleteValue(k, v)
                except OSError:
                    pass
            else:
                winreg.SetValueEx(k, v, 0, winreg.REG_DWORD, int(old))
    data.pop("ads", None)
    with open(BACKUP, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return _r("Restored. Removed apps can be reinstalled from the Microsoft Store.")


# --------------------------------------------------------------- Chrome / Edge health check
BROWSERS = {"Chrome": ("Google", "Chrome", "User Data"), "Edge": ("Microsoft", "Edge", "User Data"),
            "Brave": ("BraveSoftware", "Brave-Browser", "User Data")}


def _dir_size(path, budget=4.0):
    import time
    total, t0 = 0, time.time()
    for root, dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
        if time.time() - t0 > budget:
            break
    return total


def _proc_running(exe):
    if not IS_WIN:
        return False
    out = _run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH"])
    return exe.lower() in out.lower()


def chrome_check(args, confirm):
    import json
    base = os.environ.get("LOCALAPPDATA", "")
    found = [(n, os.path.join(base, *p)) for n, p in BROWSERS.items() if base and os.path.isdir(os.path.join(base, *p))]
    if not found:
        return _r("No Chrome/Edge/Brave profile found on this PC.")
    want_clear = "clear" in args.split()
    lines = ["## Browser health check"]
    clear_targets = []
    for name, root in found:
        lines.append(f"\n### {name}")
        try:
            with open(os.path.join(root, "Local State"), encoding="utf-8") as f:
                ls = json.load(f)
        except Exception:
            ls = {}
        perf = ls.get("performance_tuning", {}).get("high_efficiency_mode", {})
        ms = perf.get("state")
        if ms in (None, 0, False):
            lines.append("- **Memory Saver: OFF or unknown** - turn it on (Settings > Performance). Google says it can "
                         "cut Chrome's memory use by up to 40% / 10 GB by sleeping inactive tabs - useful with FL Studio open.")
        else:
            lines.append("- Memory Saver: on")
        if ls.get("background_mode", {}).get("enabled", True):
            lines.append("- **'Continue running background apps when closed' is ON** - turn off (Settings > System) "
                         "so the browser uses 0 RAM when you close it.")
        if ls.get("hardware_acceleration_mode", {}).get("enabled") is False:
            lines.append("- **Hardware acceleration is OFF** - turn it on (Settings > System) so your GPU does the "
                         "video/page drawing instead of the CPU.")
        try:
            with open(os.path.join(root, "Default", "Preferences"), encoding="utf-8") as f:
                prefs = json.load(f)
            exts = prefs.get("extensions", {}).get("settings", {})
            active = []
            for eid, e in exts.items():
                if e.get("location") in (5, 10) or e.get("state", 1) == 0:  # component/external-component, disabled
                    continue
                nm = (e.get("manifest") or {}).get("name") or eid
                if not nm.startswith("__MSG_"):
                    active.append(nm)
            lines.append(f"- Extensions enabled: **{len(active)}**" + (": " + ", ".join(active[:15]) if active else ""))
            if len(active) > 6:
                lines.append("  A DebugBear test of 5,000 extensions found most add little, but some add 500 ms+ to every "
                             "page; an academic study of 72 extensions found measurable slowdowns. Remove ones you don't use "
                             "(content blockers are the exception - they usually speed pages up).")
        except Exception:
            lines.append("- Couldn't read extensions (profile in use or different profile name).")
        cache_dirs = [os.path.join(root, "Default", d) for d in ("Cache", "Code Cache", "GPUCache")]
        size = sum(_dir_size(d) for d in cache_dirs if os.path.isdir(d))
        lines.append(f"- Cache size: {size / 1e9:.2f} GB (safe to clear; it rebuilds as you browse)")
        clear_targets.append((name, cache_dirs, size))
    lines.append("\nSources: https://www.macrumors.com/how-to/reduce-chrome-memory-cpu-usage , "
                 "https://www.debugbear.com/blog/chrome-extensions-website-performance , https://arxiv.org/abs/2404.06827")
    lines.append("Open Chrome's performance page: run `chrome://settings/performance` in the address bar.")
    if want_clear:
        running = [n for n, _, _ in clear_targets if _proc_running({"Chrome": "chrome.exe", "Edge": "msedge.exe", "Brave": "brave.exe"}[n])]
        if running:
            return _r("\n".join(lines) + f"\n\nClose {', '.join(running)} first, then run `/optimize chrome clear yes`.")
        if not confirm:
            total = sum(s for _, _, s in clear_targets)
            return {"text": "\n".join(lines) + f"\n\nWill delete {total / 1e9:.2f} GB of browser cache (not history, "
                            "passwords, cookies or tabs). This cannot be undone: the cache rebuilds itself as you "
                            "browse. /changes will list it.", "needs_confirm": True, "confirm_cmd": "/optimize chrome clear yes"}
        freed = 0
        for _, dirs, size in clear_targets:
            for d in dirs:
                if os.path.isdir(d) and not os.path.islink(d):
                    shutil.rmtree(d, ignore_errors=True)
            freed += size
        try:
            from kaiyou import journal
            journal.record("browser-cache", f"Cleared {freed / 1e9:.2f} GB of browser cache (Cache, Code Cache, GPUCache); "
                           "cannot be undone, it rebuilds itself", {"type": "cleared", "what": "browser cache", "bytes": int(freed)})
        except Exception:
            pass
        return _r(f"Cleared about {freed / 1e9:.2f} GB of browser cache.")
    lines.append("Clear caches with `/optimize chrome clear` (browser must be closed).")
    return _r("\n".join(lines))


# --------------------------------------------------------------- maintenance watchdog (runs when idle)
WATCH_INTERVAL = 24 * 3600


def _startup_entries():
    names = set()
    if IS_WIN:
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                        for i in range(winreg.QueryInfoKey(k)[1]):
                            names.add(winreg.EnumValue(k, i)[0])
                except OSError:
                    pass
        except Exception:
            pass
        folder = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
        try:
            names |= {f for f in os.listdir(folder) if not f.lower().endswith(".ini")}
        except Exception:
            pass
    return sorted(names)


def _temp_size():
    d = os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp"
    return _dir_size(d, budget=3.0) if os.path.isdir(d) else 0


def maintenance_check(force=False):
    """Cheap read-only health check. Returns an alert string, or None when all is fine / not due yet."""
    import json, time
    try:
        with open(BACKUP, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    w = data.get("watch", {})
    if not force and time.time() - w.get("last", 0) < WATCH_INTERVAL:
        return None
    alerts = []
    entries = _startup_entries()
    known = set(w.get("startup", entries))
    new = [e for e in entries if e not in known]
    if new:
        alerts.append("New startup program(s): " + ", ".join(new) + " - `/startup` to review.")
    if IS_WIN:
        pk = {p["name"] for p in _appx_list()}
        promo = sorted(n for n in pk if n in DEBLOAT_SAFE or any(x in n for x in DEBLOAT_ASK))
        newpromo = [n for n in promo if n not in set(w.get("promo", promo))]
        if newpromo:
            alerts.append("Promo apps came back (often after Windows updates): " + ", ".join(newpromo) +
                          " - `/optimize debloat` to remove.")
        w["promo"] = promo
    for root, total, free in probe_disks():
        if total and free / total < 0.12:
            alerts.append(f"{root} is {100 - free / total * 100:.0f}% full - `/big` and `/clean` can help.")
    tmp = _temp_size()
    if tmp > 3e9:
        alerts.append(f"Temp files are using {tmp / 1e9:.1f} GB - `/clean` to clear old ones.")
    w.update(last=time.time(), startup=entries)
    data["watch"] = w
    try:
        os.makedirs(os.path.dirname(BACKUP), exist_ok=True)
        with open(BACKUP, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass
    return ("**Maintenance check:**\n- " + "\n- ".join(alerts)) if alerts else None


def on_idle(ctx=None):
    """Called by KaiYou's background worker when you're idle. Read-only; returns an alert or None."""
    try:
        return maintenance_check()
    except Exception:
        return None


# --------------------------------------------------------------- /doctor - find problems (read-only)
DOCTOR_PS = {
    "disks": "Get-PhysicalDisk | ForEach-Object { \"$($_.FriendlyName)|$($_.MediaType)|$($_.HealthStatus)|$($_.OperationalStatus)\" }",
    "devices": "Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode <> 0' -ErrorAction SilentlyContinue | "
               "ForEach-Object { \"$($_.Name)|$($_.PNPClass)|$($_.ConfigManagerErrorCode)\" }",
    "system": "$e = Get-WinEvent -FilterHashtable @{LogName='System'; Level=1,2; StartTime=(Get-Date).AddDays(-7)} "
              "-MaxEvents 400 -ErrorAction SilentlyContinue; $e | Group-Object ProviderName,Id | Sort-Object Count -Desc | "
              "Select-Object -First 12 | ForEach-Object { \"$($_.Count)|$($_.Name)|$(($_.Group[0].Message -split \"`n\")[0])\" }",
    "apps": "Get-WinEvent -FilterHashtable @{LogName='Application'; Id=1000; StartTime=(Get-Date).AddDays(-7)} "
            "-MaxEvents 300 -ErrorAction SilentlyContinue | ForEach-Object { $_.Properties[0].Value } | "
            "Group-Object | Sort-Object Count -Desc | Select-Object -First 8 | ForEach-Object { \"$($_.Count)|$($_.Name)\" }",
    "defender": "try { $m = Get-MpComputerStatus; \"$($m.RealTimeProtectionEnabled)|$($m.AntivirusSignatureAge)|$($m.QuickScanAge)\" } catch { '' }",
}

KNOWN_EVENTS = {
    ("Microsoft-Windows-Kernel-Power", "41"): "Unexpected shutdown/restart (power loss, crash, or PSU/overclock instability)",
    ("Microsoft-Windows-WER-SystemErrorReporting", "1001"): "Blue screen (BSOD) recorded",
    ("BugCheck", "1001"): "Blue screen (BSOD) recorded",
    ("Microsoft-Windows-WHEA-Logger", "18"): "Hardware error reported by the CPU (fatal) - often unstable overclock/XMP",
    ("Microsoft-Windows-WHEA-Logger", "19"): "Corrected hardware error - harmless if rare, check XMP/OC if frequent",
    ("Microsoft-Windows-WHEA-Logger", "17"): "Corrected PCIe error - often a GPU/NVMe link; update chipset drivers/BIOS",
    ("disk", "7"): "Bad block on a disk - back up that drive now",
    ("disk", "153"): "Disk I/O retried - possible failing drive or cable",
    ("Ntfs", "55"): "File system corruption detected - run chkdsk",
    ("Microsoft-Windows-DistributedCOM", "10016"): "Harmless DCOM permission noise - Microsoft says to ignore it",
    ("nvlddmkm", "13"): "NVIDIA driver error/TDR - update or clean-install the GPU driver",
    ("Display", "4101"): "GPU driver stopped responding and recovered (TDR)",
}


def _doctor_probe():
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(max_workers=5) as ex:
        futs = {k: ex.submit(_ps, v, 25) for k, v in DOCTOR_PS.items()}
        return {k: f.result() for k, f in futs.items()}


def _pending_reboot():
    keys = [r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending"]
    if not IS_WIN:
        return False
    import winreg
    for k in keys:
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, k))
            return True
        except OSError:
            pass
    return False


def _uptime_days():
    if not IS_WIN:
        return None
    try:
        import ctypes
        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        return ctypes.windll.kernel32.GetTickCount64() / 86400000.0
    except Exception:
        return None


def doctor(args):
    a = args.split()
    if a[:1] == ["repair"]:
        if not IS_WIN:
            return _r("Repair only works on Windows.")
        if a[-1] != "yes":
            return {"text": "This opens an **administrator** PowerShell (Windows will ask for permission) and runs "
                            "Microsoft's built-in repair tools:\n- `DISM /Online /Cleanup-Image /RestoreHealth` "
                            "(repairs the Windows image)\n- `sfc /scannow` (repairs system files)\nTakes 10-30 minutes; "
                            "safe to keep using the PC.", "needs_confirm": True, "confirm_cmd": "/doctor repair yes"}
        cmd = ("DISM /Online /Cleanup-Image /RestoreHealth; sfc /scannow; "
               "Write-Host 'Done - restart when convenient.'; Read-Host 'Press Enter to close'")
        try:
            import ctypes
            ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe", f'-NoProfile -Command "{cmd}"', None, 1)
            return _r("Opened the admin repair window - approve the Windows prompt.")
        except Exception as e:
            return _r(f"Couldn't start repair: {e}")
    if not IS_WIN:
        return _r("/doctor reads Windows event logs and device status - it only works on Windows.")

    p = _doctor_probe()
    problems, notes = [], []
    for line in p["disks"].splitlines():
        parts = line.split("|")
        if len(parts) == 4 and parts[2].strip() and parts[2].strip().lower() != "healthy":
            problems.append(f"**Drive '{parts[0]}' reports {parts[2]} / {parts[3]}** - back it up now.")
        elif len(parts) == 4:
            notes.append(f"Drive {parts[0]} ({parts[1]}): {parts[2]}")
    for line in p["devices"].splitlines():
        parts = line.split("|")
        if len(parts) == 3 and parts[0]:
            if parts[2].strip() == "22":
                notes.append(f"Disabled device: {parts[0]} ({parts[1]}). Leave disabled if intentional.")
            else:
                problems.append(f"Device problem: **{parts[0]}** ({parts[1]}), code {parts[2]}. "
                                "Check Device Manager for details.")
    sys_lines = []
    for line in p["system"].splitlines():
        parts = line.split("|", 2)
        if len(parts) < 2:
            continue
        count, name = parts[0], parts[1]
        prov, _, eid = name.rpartition(", ")
        meaning = KNOWN_EVENTS.get((prov.strip(), eid.strip()))
        if meaning and "Harmless" in meaning:
            continue
        msg = meaning or (parts[2][:110] if len(parts) > 2 else "")
        sys_lines.append(f"- {count}x **{prov.strip()}** (event {eid.strip()}): {msg}")
    if sys_lines:
        problems.append("System errors in the last 7 days:\n" + "\n".join(sys_lines[:8]))
    crashes = [l.split("|", 1) for l in p["apps"].splitlines() if "|" in l]
    if crashes:
        problems.append("Apps that crashed this week: " + ", ".join(f"**{n}** ({c}x)" for c, n in crashes) +
                        ("\n  FL Studio crashes are usually a plugin - check FL's crash log or run plugins bridged."
                         if any("fl" in n.lower() for _, n in crashes) else ""))
    d = p["defender"].split("|")
    if len(d) == 3 and d[0]:
        if d[0].lower() != "true":
            problems.append("**Microsoft Defender real-time protection is OFF** - turn it on unless another antivirus is active.")
        elif d[1].isdigit() and int(d[1]) > 7:
            problems.append(f"Defender virus definitions are {d[1]} days old - run Windows Update.")
    if _pending_reboot():
        problems.append("Windows is waiting for a **restart** to finish updates.")
    up = _uptime_days()
    if up and up > 14:
        notes.append(f"PC has been on for {up:.0f} days - a restart clears leaks and applies updates.")
    rb = probe_rebar()  # quick GPU sanity via nvidia-smi
    if shutil.which("nvidia-smi"):
        t = _run(["nvidia-smi", "--query-gpu=temperature.gpu,clocks_throttle_reasons.active", "--format=csv,noheader,nounits"])
        if t.strip():
            temp = t.split(",")[0].strip()
            if temp.isdigit() and int(temp) >= 83:
                problems.append(f"GPU is at {temp} C at idle/now - check fans, dust and case airflow.")
            notes.append(f"GPU temp {temp} C" + ("" if rb is None else f", Resizable BAR {'on' if rb['enabled'] else 'off'}"))

    text = "## PC doctor\n"
    text += ("\n".join(f"- {x}" for x in problems) if problems else "No problems found in drives, devices, event logs or security. ")
    if notes:
        text += "\n\n**Info:** " + " · ".join(notes)
    text += ("\n\n**Fix tools:** `/doctor repair` (Microsoft DISM + SFC system repair) · `/optimize` · `/clean` · "
             "`/startup`. For crackles in FL Studio see `/optimize music`.")
    out = _r(text)
    if problems:
        out["llm_followup"] = ("Explain these PC problems in plain words for a non-expert, most serious first, with the "
                               "exact next step for each. Don't invent causes beyond what the events say.")
    return out


def run(name, args=""):
    try:
        if name == "doctor":
            return doctor((args or "").strip().lower())
        a = (args or "").strip().lower().split()
        if a[:1] == ["apply"]:
            return apply(a[-1] == "yes")
        if a[:1] == ["debloat"]:
            return debloat(" ".join(args.split()[1:]), a[-1] == "yes")
        if a[:1] == ["chrome"] or a[:1] == ["browser"]:
            return chrome_check(" ".join(a[1:]), a[-1] == "yes")
        if a[:1] == ["undo"]:
            return undo(a[-1] == "yes")
        if a[:1] == ["watch"]:
            return _r(maintenance_check(force=True) or "Maintenance check: all good. KaiYou re-checks daily while you're idle.")
        if a[:1] == ["myths"]:
            return {"text": myths(), "needs_confirm": False, "confirm_cmd": None}
        focus = a[0] if a and a[0] in ("gaming", "music") else ""
        text = scan(focus)
        return {"text": text, "needs_confirm": False, "confirm_cmd": None,
                "llm_followup": "Summarize this PC scan in 3 short bullet points: the single most valuable fix first, "
                                "mention music or audio only if the scan focus is music, and don't invent numbers."}
    except Exception as e:
        return {"text": f"Optimizer error: {e}", "needs_confirm": False, "confirm_cmd": None}
