"""tinySA Updater builder: one menu in the console for building, running, testing and checking this machine.

Start it with build.bat. Everything at the top of the menu is detected from the machine each time the menu is
drawn; nothing is typed in or remembered.

  python tools/builder.py            the menu
  python tools/builder.py --render   print the menu once and exit (no input)

Standard library only, so it runs before anything is installed."""
import datetime
import os
import platform
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build as BUILD  # noqa: E402  the one build recipe (tools/build.py)

WIDTH = 72                    # narrowest box, for an 80-column console; above this the box fills the window
DIST_DIR = os.path.join(ROOT, "dist")
PY_MIN = (3, 15)              # Python 3.15: the newest release series every pinned package supports
PIP_MIN = "24.0"
OLD_PYTHON = "PYTHON %d.%d IS NEEDED" % PY_MIN
TINYSA_IDS = {("1781", "0a44"), ("0483", "5740")}   # the tinySA's USB IDs (new firmware, older firmware)
WEBVIEW2_KEYS = [                                   # Microsoft: "Detect if a WebView2 Runtime is already installed"
    ("HKEY_LOCAL_MACHINE", r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
    ("HKEY_CURRENT_USER", r"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
]


# ---------------------------------------------------------------- text
def caps(s):
    return str(s).upper()


class Paint:
    """ANSI colors when the console supports them (Windows 10+); plain text otherwise."""

    def __init__(self, on=None):
        if on is None:
            on = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
            if on and os.name == "nt":
                on = _enable_windows_ansi()
        self.on = on

    def __call__(self, text, code):
        return "\033[%sm%s\033[0m" % (code, text) if self.on else text

    def accent(self, t): return self(t, "1;36")
    def dim(self, t): return self(t, "2")
    def bad(self, t): return self(t, "1;31")
    def good(self, t): return self(t, "1;32")
    def warn(self, t): return self(t, "1;33")


def _enable_windows_ansi():
    """SetConsoleMode with ENABLE_VIRTUAL_TERMINAL_PROCESSING (0x0004) on the console's output handle."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)                       # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not k.GetConsoleMode(h, ctypes.byref(mode)):
            return False
        return bool(k.SetConsoleMode(h, mode.value | 0x0004))
    except Exception:
        return False


def run(cmd, timeout=15):
    """Output of a command, or '' if it is missing, fails or takes too long."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""


def _vt(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def python_ok(ver):
    return _vt(ver)[:2] >= PY_MIN


# ---------------------------------------------------------------- detection
def webview2_version():
    """The Edge WebView2 Runtime's version from the registry, or '' when it is not installed (Windows only)."""
    if os.name != "nt":
        return ""
    import winreg
    for hive, key in WEBVIEW2_KEYS:
        try:
            with winreg.OpenKey(getattr(winreg, hive), key) as k:
                pv, _ = winreg.QueryValueEx(k, "pv")
            if pv and pv != "0.0.0.0":
                return str(pv)
        except OSError:
            continue
    return ""


def tinysa_ports():
    """COM ports of plugged-in tinySAs, or None when pyserial is not installed yet."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    return sorted(p.device for p in list_ports.comports()
                  if p.vid is not None and ("%04x" % p.vid, "%04x" % p.pid) in TINYSA_IDS)


def detect():
    sysname = platform.system()
    arch = {"amd64": "X64", "x86_64": "X64", "arm64": "ARM64", "aarch64": "ARM64"}.get(platform.machine().lower(),
                                                                                          caps(platform.machine()))
    osname = ("WINDOWS %s" % platform.release()) if sysname == "Windows" else caps(sysname + " " + platform.release())
    return {"sys": sysname, "arch": arch, "os": osname, "python": platform.python_version(),
            "webview2": webview2_version(), "ports": tinysa_ports(),
            "version": BUILD.get_version(os.path.join(ROOT, BUILD.VERSION_FILE))}


# ---------------------------------------------------------------- the menu
def options(s):
    """(key, label, detail, reason it cannot run here or '') for every menu line, from what was detected."""
    py_why = "" if python_ok(s["python"]) else OLD_PYTHON
    win_why = "" if (s["sys"], s["arch"]) == ("Windows", "X64") else "WINDOWS X64 ONLY"
    return [
        ("BUILD", [
            ("1", "BUILD APP", "WINDOWS X64", win_why or py_why)]),
        ("TEST", [
            ("2", "RUN FROM SOURCE", "", py_why),
            ("3", "RUN TESTS", "LINT, UNIT, THEN E2E", py_why)]),
        ("TOOLS", [
            ("4", "CHECK AND INSTALL REQUIREMENTS", "", ""),
            ("5", "OPEN OUTPUT FOLDER", "", ""),
            ("6", "CLEAN OLD BUILDS", "", "")]),
    ]


def available(s, key):
    for _, items in options(s):
        for k, _l, _d, why in items:
            if k == key:
                return not why
    return key == "0"


def _fit(text, width):
    text = caps(text)
    return text if len(text) <= width else text[:width - 1] + "…"


def window_cols():
    return shutil.get_terminal_size((120, 40)).columns


def box_width():
    """The box fills the window, never wider than it, and never narrower than WIDTH unless the window is."""
    cols = window_cols()
    return max(20, min(max(WIDTH, cols - 4), cols - 2))


def render(s, paint=None, last=""):
    """The whole menu as lines. Every line is the same width; color codes do not count toward it."""
    p = paint or Paint(False)
    W = box_width()
    top, mid, bot = "╔" + "═" * W + "╗", "╠" + "═" * W + "╣", "╚" + "═" * W + "╝"

    def row(plain, colored=None):
        plain = _fit(plain, W - 4)
        return "║   " + (colored if colored is not None else plain) + " " * (W - 3 - len(plain)) + "║"

    def kv(label, value, bad=False):
        plain = _fit("%-9s %s" % (label, value), W - 4)
        rest = plain[9:]
        return row(plain, p.accent(plain[:9]) + (p.bad(rest) if bad else rest))

    title = "TINYSA UPDATER BUILDER  ·  ADMIN"
    ports = s["ports"]
    tinysa = ("INSTALL REQUIREMENTS FIRST" if ports is None else ", ".join(ports) if ports else "NONE PLUGGED IN")
    py_bad = not python_ok(s["python"])
    lines = [top, row(title, p.accent(title)), mid,
             kv("SYSTEM", "%s  ·  %s" % (s["os"], s["arch"])),
             kv("PYTHON", s["python"] + ("  ·  " + OLD_PYTHON if py_bad else ""), bad=py_bad),
             kv("WEBVIEW2", s["webview2"] or ("NOT INSTALLED · FROM MICROSOFT" if s["sys"] == "Windows" else "WINDOWS ONLY"),
                bad=s["sys"] == "Windows" and not s["webview2"]),
             kv("TINYSA", tinysa), mid, row("")]
    for section, items in options(s):
        head = caps("%s - %s" % (section, s["version"])) if section == "BUILD" else caps(section)
        lines.append(row(head, p.accent(head)))
        for k, label, detail, why in items:
            plain = _fit("%5s  %-30s %s" % ("[%s]" % k, label, why or detail), W - 4)
            lines.append(row(plain, p.dim(plain) if why else p.accent(plain[:5]) + plain[5:]))
        lines.append(row(""))
    lines.append(row("  [0]  EXIT", p.accent("  [0]") + "  EXIT"))
    lines.append(row(""))
    if last:
        lines.append(mid)
        lines.append(row(last, (p.bad if last.startswith("FAILED") else p.good)(_fit(last, W - 4))))
    lines.append(bot)
    return lines


# ---------------------------------------------------------------- shared helpers
def ask_yes(question):
    try:
        return input("   " + caps(question) + " (Y/N): ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def human(n):
    for unit in ("BYTES", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "BYTES" else ("%.1f %s" % (n, unit))
        n /= 1024.0


def rel_path(path):
    """path from the builder's folder, or the whole path when it is on another drive"""
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


def row_line(name, value):
    return "   %-26s %s" % (caps(name), value)


def log_tail(log, n=40):
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            return [ln.rstrip() for ln in f if ln.strip()][-n:]
    except OSError:
        return []


def fail_reason(log):
    for line in reversed(log_tail(log)):
        if re.search(r"error|failed|not found|cannot|could not|denied", line, re.I) and not line.startswith("==="):
            return re.sub(r"^\s*(\w+\.)*\w*(Error|Exception):\s*", "", line).strip() or line.strip()
    tail = log_tail(log, 1)
    return tail[-1].strip() if tail else "NO OUTPUT"


def run_step(label, cmd, log, paint, call=subprocess.call, cwd=ROOT, summary=None):
    """One step: a single row with its result, its full output in the log, and on a failure the reason on the
    same row. True when it worked."""
    print("   %-26s " % caps(label), end="", flush=True)
    t0 = time.time()
    start = os.path.getsize(log) if os.path.exists(log) else 0
    with open(log, "a", encoding="utf-8", errors="replace") as f:
        f.write("\n=== %s ===\n%s\n" % (label, subprocess.list2cmdline(cmd)))
        f.flush()
        try:
            rc = call(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except OSError as e:
            f.write("%s\n" % e)
            rc = 1
    secs = time.time() - t0
    took = ("%d MIN" % round(secs / 60)) if secs >= 90 else ("%d S" % max(1, round(secs)))
    extra = ""
    if summary:
        with open(log, encoding="utf-8", errors="replace") as f:
            f.seek(start)
            extra = summary(f.read())
    width = max(20, box_width() - 32)
    if rc == 0:
        print(paint.good(_fit("DONE · " + (extra + " · " if extra else "") + took, width)))
    else:
        print(paint.bad(_fit("FAILED · " + (extra or fail_reason(log)), width)))
    return rc == 0


def new_log(kind, version):
    os.makedirs(DIST_DIR, exist_ok=True)
    log = os.path.join(DIST_DIR, "tinySA Updater %s %s-log.txt" % (version, kind))
    with open(log, "w", encoding="utf-8") as f:
        f.write("tinySA Updater %s log · %s\n" % (kind, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    return log


def pip_install(*req_files):
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    for r in req_files:
        cmd += ["-r", os.path.join(ROOT, r)]
    return cmd


# ---------------------------------------------------------------- [1] build
def act_build(s, paint):
    version = s["version"]
    log = new_log("build", version)
    rel = rel_path(log)
    missing = [n for n, st, ok in requirement_rows(s) if not ok and _req_group(n) == "app"]
    if missing:
        if not ask_yes("PyInstaller and the app's packages are needed. Install them now"):
            return "FAILED · NOT INSTALLED · " + ", ".join(caps(m) for m in missing)
        if not run_step("Packages", pip_install("requirements-build.txt"), log, paint):
            return "FAILED · PIP COULD NOT INSTALL THE BUILD TOOLS · SEE " + rel
    if not run_step("App", [sys.executable, os.path.join(ROOT, "tools", "build.py")], log, paint):
        return "FAILED · THE BUILD STOPPED · SEE " + rel
    name = BUILD.app_name(version)
    path = os.path.join(DIST_DIR, name, name + ".exe")
    if not os.path.exists(path):
        return "FAILED · THE BUILD ENDED BUT %s.exe IS MISSING · SEE %s" % (name, rel)
    print(row_line("Full log", caps(rel)))
    return "BUILD DONE · DIST%s%s · %s" % (os.sep, name, human(_size(os.path.dirname(path))))


# ---------------------------------------------------------------- [2] run from source
def act_run(s, paint):
    missing = [n for n, st, ok in requirement_rows(s) if not ok and _req_group(n) == "app" and n != "pyinstaller"]
    if missing:
        return "FAILED · MISSING · %s · RUN [4] FIRST" % ", ".join(caps(m) for m in missing)
    log = new_log("run", s["version"])
    print(row_line("App", paint.accent("RUNNING · CLOSE ITS WINDOW TO COME BACK")), flush=True)
    with open(log, "a", encoding="utf-8", errors="replace") as f:
        rc = subprocess.call([sys.executable, "-m", "tinysa_updater"], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL)
    print(row_line("Full log", caps(rel_path(log))))
    return "APP CLOSED" if rc == 0 else "FAILED · THE APP STOPPED WITH CODE %d · SEE %s" % (rc, rel_path(log))


# ---------------------------------------------------------------- [3] tests
def pytest_summary(text):
    """'28 PASSED' (and failures) from pytest's last line."""
    m = re.findall(r"(\d+) (passed|failed|error|errors|skipped)", text)
    return ", ".join("%s %s" % (n, w) for n, w in m) if m else ""


def act_tests(s, paint):
    missing = [n for n, st, ok in requirement_rows(s) if not ok and _req_group(n) in ("app", "tests")]
    if missing:
        return "FAILED · MISSING · %s · RUN [4] FIRST" % ", ".join(caps(m) for m in missing)
    log = new_log("test", s["version"])
    rel = rel_path(log)
    steps = [("Lint", [sys.executable, "-m", "ruff", "check", ROOT], None),
             ("Unit tests", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                             os.path.join(ROOT, "tests", "test_units.py")], pytest_summary),
             ("E2E tests", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                            os.path.join(ROOT, "tests", "e2e")], pytest_summary)]
    ok = True
    for label, cmd, summ in steps:
        ok = run_step(label, cmd, log, paint, summary=summ) and ok
    print(row_line("Full log", caps(rel)))
    return "TESTS PASSED" if ok else "FAILED · SEE " + rel


# ---------------------------------------------------------------- [4] requirements
def _specs(req_file, seen=None):
    """Pinned specs from a requirements file, following -r lines (constraints are not requirements)."""
    seen = seen if seen is not None else set()
    out = []
    path = os.path.join(ROOT, req_file)
    if path in seen:
        return out
    seen.add(path)
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if not line or line.startswith("-c"):
                continue
            if line.startswith("-r"):
                out += _specs(line[2:].strip(), seen)
            else:
                out.append(line)
    return out


def pip_version():
    m = re.search(r"pip (\d+(?:\.\d+)*)", run([sys.executable, "-m", "pip", "--version"], timeout=30))
    return m.group(1) if m else ""


def _installed(name):
    try:
        from importlib import metadata
        return metadata.version(name)
    except Exception:
        return ""


APP_FILES = ("requirements-build.txt",)
TEST_FILES = ("requirements-test.txt",)
TEST_NAMES = {re.split(r"[=<>!~ ]", sp, maxsplit=1)[0].lower() for f in TEST_FILES for sp in _specs(f)}


def requirement_rows(s):
    """(name, state, ok) for each requirement."""
    rows = [("Python", s["python"] if python_ok(s["python"]) else "%s · NEEDS %d.%d" % ((s["python"],) + PY_MIN),
             python_ok(s["python"]))]
    pv = pip_version()
    pip_ok = bool(pv) and _vt(pv) >= _vt(PIP_MIN)
    rows.append(("Pip", pv if pip_ok else ("%s · NEEDS %s OR NEWER" % (pv, PIP_MIN) if pv else "MISSING"), pip_ok))
    for f in APP_FILES + TEST_FILES:
        for spec in _specs(f):
            name, want = spec.split("==", 1)
            ver = _installed(name)
            label = name + (" (tests)" if f in TEST_FILES else "")
            ok = ver == want
            rows.append((label, ver if ok else ("%s · NEEDS %s" % (ver, want) if ver else "MISSING"), ok))
    if s["sys"] == "Windows":
        rows.append(("Edge WebView2", s["webview2"] or "NOT INSTALLED · FROM MICROSOFT", bool(s["webview2"])))
    return rows


def _req_group(name):
    if name == "Pip":
        return "pip"
    if name.endswith("(tests)"):
        return "tests"
    return "" if name in ("Python", "Edge WebView2") else "app"


def _req_draw(rows, shown, paint, tail=()):
    """the whole [4] screen, drawn again so each row's value changes where it is"""
    if os.name == "nt":
        os.system("cls")
    else:
        print("\033[2J\033[H" if paint.on else "\n", end="")
    print()
    width = max(20, box_width() - 32)
    for name, state, ok in rows:
        st, good = shown.get(name, (state, ok))
        col = paint.good if good else (paint.accent if good is None else paint.bad)
        print(row_line(name, col(_fit(st, width))), flush=True)
    for line in tail:
        print(line, flush=True)


def act_requirements(s, paint):
    rows = requirement_rows(s)
    shown = {}
    _req_draw(rows, shown, paint)
    if not python_ok(s["python"]):
        return "FAILED · %s · CLOSE THE BUILDER AND START BUILD.BAT AGAIN" % OLD_PYTHON
    todo = [n for n, st, ok in rows if not ok and _req_group(n)]
    if not todo:
        bad = [n for n, st, ok in rows if not ok]
        return "REQUIREMENTS OK" if not bad else "STILL MISSING · " + ", ".join(caps(b) for b in bad)
    question = "Install the %d missing item%s now" % (len(todo), "" if len(todo) == 1 else "s")
    yes = ask_yes(question)                            # the one question for everything missing
    asked = ("   " + caps(question) + " (Y/N): " + ("Y" if yes else "N"),)
    if not yes:
        return "NOTHING INSTALLED · STILL MISSING · " + ", ".join(caps(n) for n in todo)
    log = new_log("requirements", s["version"])
    rel = rel_path(log)
    steps = [("pip", [sys.executable, "-m", "pip", "install", "--upgrade", "pip>=" + PIP_MIN]),
             ("app", pip_install(*APP_FILES)),
             ("tests", pip_install(*TEST_FILES))]
    with open(log, "a", encoding="utf-8", errors="replace") as f:
        for group, cmd in steps:
            names = [n for n in todo if _req_group(n) == group]
            if not names:
                continue
            for n in names:
                shown[n] = ("INSTALLING", None)
            _req_draw(rows, shown, paint, asked)
            f.write("\n=== %s ===\n%s\n" % (group, subprocess.list2cmdline(cmd)))
            f.flush()
            try:
                subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=ROOT)
            except OSError as e:
                f.write("%s\n" % e)
            f.flush()
            now = {n: (st, ok) for n, st, ok in requirement_rows(s)}
            for n in names:
                st, ok = now.get(n, ("MISSING", False))
                shown[n] = ("INSTALLED " + st if ok else "FAILED · SEE FULL LOG", ok)
    _req_draw(rows, shown, paint, asked + (row_line("Full log", caps(rel)),))
    bad = [n for n, st, ok in requirement_rows(s) if not ok]
    return "REQUIREMENTS OK" if not bad else "STILL MISSING · " + ", ".join(caps(b) for b in bad)


# ---------------------------------------------------------------- [5] [6] output folder
def open_folder(path):
    os.makedirs(path, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(path)                                 # noqa: S606
        return True
    try:
        return subprocess.call(["open" if sys.platform == "darwin" else "xdg-open", path],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
    except OSError:
        return False


def act_open(s, paint):
    if open_folder(DIST_DIR):
        return "OPENED THE OUTPUT FOLDER"
    return "FAILED · NOTHING ON THIS COMPUTER COULD OPEN " + DIST_DIR


def _size(path):
    try:
        if os.path.islink(path) or not os.path.isdir(path):
            return os.lstat(path).st_size
    except OSError:
        return 0
    total = 0
    for d, _, fs in os.walk(path):
        for f in fs:
            try:
                total += os.lstat(os.path.join(d, f)).st_size
            except OSError:
                pass
    return total


def old_builds():
    """Everything a build leaves: dist/* and the build/ work folder."""
    items = []
    if os.path.isdir(DIST_DIR):
        items += [os.path.join(DIST_DIR, n) for n in sorted(os.listdir(DIST_DIR))]
    work = os.path.join(ROOT, "build")
    if os.path.isdir(work):
        items.append(work)
    return items


def act_clean(s, paint):
    items = old_builds()
    if not items:
        return "NOTHING TO CLEAN"
    for p_ in items:
        print(row_line(_fit(os.path.basename(p_), 26), human(_size(p_))))
    total = sum(_size(p_) for p_ in items)
    if not ask_yes("Delete these %d item%s (%s)" % (len(items), "" if len(items) == 1 else "s", human(total))):
        return "NOTHING DELETED"
    failed = []
    for p_ in items:
        try:
            if os.path.isdir(p_) and not os.path.islink(p_):
                shutil.rmtree(p_)
            else:
                os.remove(p_)
        except OSError:
            failed.append(os.path.basename(p_))
    if failed:
        return "FAILED · IN USE · " + ", ".join(caps(f) for f in failed) + " · CLOSE THE APP AND TRY AGAIN"
    return "CLEANED · %s FREED" % human(total)


# ---------------------------------------------------------------- setup.bat: everything in one go
INSTALL_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Programs", "tinySA Updater")


def shortcut_cmd():
    """PowerShell that puts tinySA Updater.lnk on the Desktop for the app named in TSA_TARGET (passed in the
    environment, so the path, which can hold $ or other special characters, is never part of the command)."""
    ps = ("$ErrorActionPreference='Stop'; $t=$env:TSA_TARGET; $d=[Environment]::GetFolderPath('Desktop'); "
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'tinySA Updater.lnk')); "
          "$s.TargetPath=$t; $s.WorkingDirectory=(Split-Path -Parent $t); $s.IconLocation=($t + ',0'); "
          "$s.Description='tinySA Updater'; $s.Save()")
    return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps]


def install_app(app_dir, log, paint):
    """Copy the built app folder (the exe and its _internal folder) to LOCALAPPDATA\\Programs\\tinySA Updater, so CLEAN
    OLD BUILDS never breaks it, and put its shortcut on the Desktop. Returns "" or what stopped it."""
    os.makedirs(INSTALL_DIR, exist_ok=True)
    try:
        for old in os.listdir(INSTALL_DIR):             # one app there: the newest
            p_ = os.path.join(INSTALL_DIR, old)
            if old.lower().startswith("tinysa updater") and old.lower().endswith(".exe"):
                os.remove(p_)
            elif old == "_internal" and os.path.isdir(p_) and not os.path.islink(p_):
                shutil.rmtree(p_)
        shutil.copytree(app_dir, INSTALL_DIR, dirs_exist_ok=True)
    except OSError:
        return "FAILED · TINYSA UPDATER IS OPEN · CLOSE IT AND RUN SETUP AGAIN"
    target = os.path.join(INSTALL_DIR, os.path.basename(app_dir) + ".exe")
    shutil.copytree(os.path.join(ROOT, BUILD.BUNDLED, "licenses"), os.path.join(INSTALL_DIR, "licenses"),
                    dirs_exist_ok=True)                 # the license texts of the tools packed in the app
    print(row_line("Installed", paint.good(_fit(target, max(20, box_width() - 32)))))
    env = dict(os.environ, TSA_TARGET=target)
    if not run_step("Desktop shortcut", shortcut_cmd(), log, paint,
                    call=lambda cmd, **kw: subprocess.call(cmd, env=env, **kw)):
        return "FAILED · COULD NOT MAKE THE DESKTOP SHORTCUT · SEE " + rel_path(log)
    return ""


def act_setup(s, paint):
    """[setup.bat] requirements (no question: running setup is the yes), tests, build, install, shortcut."""
    print(row_line("Setup", paint.accent("TINYSA UPDATER %s" % s["version"])), flush=True)
    rows = requirement_rows(s)
    todo = [n for n, st, ok in rows if not ok and _req_group(n)]
    log = new_log("setup", s["version"])
    rel = rel_path(log)
    if not python_ok(s["python"]):
        return "FAILED · %s" % OLD_PYTHON
    if s["sys"] == "Windows" and not s["webview2"]:
        return "FAILED · EDGE WEBVIEW2 IS NOT INSTALLED · GET IT FROM MICROSOFT, THEN RUN SETUP AGAIN"
    if todo:
        if not run_step("Pip", [sys.executable, "-m", "pip", "install", "--upgrade", "pip>=" + PIP_MIN], log, paint):
            return "FAILED · PIP · SEE " + rel
        if not run_step("Packages", pip_install(*(APP_FILES + TEST_FILES)), log, paint):
            return "FAILED · PIP COULD NOT INSTALL THE PACKAGES · SEE " + rel
        bad = [n for n, st, ok in requirement_rows(s) if not ok]
        if bad:
            return "FAILED · STILL MISSING · " + ", ".join(caps(b) for b in bad)
    else:
        print(row_line("Packages", paint.good("ALL PINNED VERSIONS INSTALLED")))
    result = act_tests(s, paint)
    if result.startswith("FAILED"):
        return result
    result = act_build(s, paint)
    if result.startswith("FAILED"):
        return result
    failed = install_app(os.path.join(DIST_DIR, BUILD.app_name(s["version"])), log, paint)
    if failed:
        return failed
    return "SETUP DONE · OPEN TINYSA UPDATER FROM THE DESKTOP"


ACTIONS = {"1": act_build, "2": act_run, "3": act_tests, "4": act_requirements, "5": act_open, "6": act_clean}


def choose_prompt():
    return "Choose 0-%d: " % max(int(k) for k in ACTIONS)


def menu():
    paint = Paint()
    last = ""
    while True:
        s = detect()
        if os.name == "nt":
            os.system("cls")
        else:
            print("\033[2J\033[H" if paint.on else "\n" * 2, end="")
        print("\n".join(render(s, paint, last)))
        try:
            c = input("   " + caps(choose_prompt())).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if c == "":
            continue
        if c == "0":
            return 0
        if c not in ACTIONS:
            last = "FAILED · %s IS NOT ON THE MENU" % caps(c)
            continue
        if not available(s, c):
            why = next(w for _, items in options(s) for k, _l, _d, w in items if k == c)
            last = "FAILED · [%s] %s" % (c, why)
            continue
        print()
        try:
            last = caps(ACTIONS[c](s, paint))
        except KeyboardInterrupt:
            last = "STOPPED"
        except SystemExit as e:
            last = "FAILED · %s" % caps(e)
        except Exception as e:                             # the menu stays up whatever an option does
            last = "FAILED · %s" % caps(e)
        try:
            input("   " + caps("Press Enter to go back to the menu"))
        except (EOFError, KeyboardInterrupt):
            return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # box lines on an older Windows console
    except Exception:
        pass
    if "--render" in argv:
        print("\n".join(render(detect(), Paint(False))))
        return 0
    if "--setup" in argv:
        paint = Paint()
        try:
            last = caps(act_setup(detect(), paint))
        except Exception as e:                             # a crash still says why
            last = "FAILED · %s" % caps(e)
        print()
        print("   " + (paint.bad if last.startswith("FAILED") else paint.good)(last))
        return 1 if last.startswith("FAILED") else 0
    return menu()


if __name__ == "__main__":
    sys.exit(main())
