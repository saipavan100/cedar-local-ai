"""Local system inspection and explicit, catalog-based Windows changes."""
import ctypes
import os
import platform
import shutil
import stat
import subprocess
import time
from pathlib import Path

from agents import approvals, jobs


def local_drives():
    kernel = ctypes.windll.kernel32
    mask = kernel.GetLogicalDrives()
    return [Path(f"{chr(65+i)}:\\") for i in range(26)
            if mask & (1 << i) and kernel.GetDriveTypeW(f"{chr(65+i)}:\\") == 3]


class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                ("remaining", ctypes.c_uint64 * 5)]


def _cpu_times():
    idle, kernel, user = (ctypes.c_uint64() for _ in range(3))
    if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        raise ctypes.WinError()
    # Windows includes idle time in the kernel counter.
    return idle.value, kernel.value + user.value


class PowerStatus(ctypes.Structure):
    _fields_ = [(k, ctypes.c_ubyte) for k in ("ac","flags","percent","saver")] + [
        ("remaining",ctypes.c_uint32), ("full",ctypes.c_uint32)]


def power_report():
    status = PowerStatus()
    if os.name != "nt" or not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return "Battery and charging status unavailable."
    if status.flags != 255 and status.flags & 128:
        return "Windows reports no system battery."
    level = f" Battery level is {status.percent}%." if status.percent <= 100 else ""
    if status.ac == 0:
        return "Your laptop is running on battery power." + level
    if status.ac != 1:
        return "Power source unavailable." + level
    if status.flags == 255:
        return "External power is connected. Charging status unavailable." + level
    return ("Your laptop is plugged in and charging." if status.flags & 8 else
            "Your laptop is plugged in but the battery is not charging.") + level


def memory_report():
    memory = MemoryStatus()
    memory.length = ctypes.sizeof(memory)
    if (os.name == "nt" and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
            and memory.total and memory.available <= memory.total):
        used = memory.total - memory.available
        return (f"Available RAM   {memory.available / 2**30:.1f} GiB\n"
                f"RAM usage   {100 * used / memory.total:.1f}% "
                f"({used / 2**30:.1f} of {memory.total / 2**30:.1f} GiB used)")
    return "RAM unavailable"


def resource_report():
    cpu, ram = "CPU unavailable", "RAM unavailable"
    if os.name != "nt":
        return cpu + "\n" + ram
    try:
        idle, total = _cpu_times()
        time.sleep(1)
        end_idle, end_total = _cpu_times()
        elapsed = end_total - total
        if elapsed > 0 and 0 <= end_idle - idle <= elapsed:
            cpu = f"CPU usage   {100 * (1 - (end_idle - idle) / elapsed):.1f}% (1-second sample)"
    except OSError:
        pass
    return cpu + "\n" + memory_report()


def storage_report():
    disks, missing = [], []
    for drive in local_drives():
        try:
            disks.append((shutil.disk_usage(drive).free, str(drive)))
        except OSError:
            missing.append(str(drive))
    if not disks:
        return "Fixed drive storage unavailable."
    lines = ["Available space on fixed drives, least to most"]
    lines.extend(f"{path}   {free/2**30:.2f} GiB free" for free,path in sorted(disks))
    if missing:
        lines.append("Unavailable drives   " + ", ".join(missing))
    return "\n".join(lines)


def system_info():
    disks = {}
    for drive in local_drives():
        try:
            usage = shutil.disk_usage(drive)
            disks[str(drive)] = {"free_GiB": round(usage.free / 2**30, 1),
                                 "total_GiB": round(usage.total / 2**30, 1)}
        except OSError:
            disks[str(drive)] = "unavailable"
    return {"windows": platform.platform(), "cpu": platform.processor(),
            "memory": memory_report(), "power": power_report(),
            "logical_processors": os.cpu_count(), "fixed_drives": disks,
            "commands": {key: shutil.which(key) for key in ("docker", "git", "winget", "python")}}


def filename_request(text):
    """Recognize short filename follow-ups without spending a model turn."""
    import re
    clean = re.sub(r"^(?:(?:can|could|would) (?:u|you) |please )+", "", text.strip(),flags=re.I)
    match = re.fullmatch(
        r"(?:(?:look|search)(?: for)?|find|locate|for|search my laptop for)\s+"
        r"(?:(?:a|the|my)\s+)?(?:files?\s+(?:named? |called )?[\"']?([\w.-]+)[\"']?"
        r"|[\"']?([\w.-]+)[\"']?\s+files?)"
        r"(?:\s+(?:in|on|across)\s+(?:my |the )?(?:laptop|pc|computer|system|all drives))?[?!.]*",
        clean, re.I)
    if not match:
        return None
    term = (match[1] or match[2]).rstrip(".")
    return term if term.casefold() not in {"", "a", "the", "my", "all", "for", "named", "name"} else None


def find_files(name, drive=""):
    """Search filenames only. Do not follow Windows junctions or links."""
    term = name.strip().casefold()
    if not term or any(c in term for c in '\\/:*?"<>|'):
        raise ValueError("Provide a filename or part of one without a path or wildcard.")
    roots = local_drives()
    if drive:
        roots = [p for p in roots if str(p).rstrip(':\\/').lower() == drive.strip().rstrip(':\\/').lower()]
    if not roots:
        raise ValueError("No matching local fixed drive available.")
    matches, scanned, skipped = [], 0, 0
    from collections import deque
    pending = deque(roots)
    deferred = deque()
    home = Path.home()
    jobs.check(f'Searching for "{name}"')
    deadline = time.monotonic() + 45
    reason = ""
    while (pending or deferred) and not reason:
        directory = pending.popleft() if pending else deferred.popleft()
        jobs.check(f'Searching {Path(directory).anchor}   {scanned:,} files checked   {len(matches)} matches')
        try:
            if time.monotonic() >= deadline:
                reason = "45 second time limit"
                break
            with os.scandir(directory) as entries:
                for entry in entries:
                    if scanned % 128 == 0:
                        jobs.check()
                    if time.monotonic() >= deadline:
                        reason = "45 second time limit"
                        break
                    try:
                        if entry.is_symlink() or (os.name == "nt" and
                                entry.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                            skipped += 1
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            folder = entry.name.casefold()
                            if folder in {"windows","program files","program files (x86)","programdata",
                                          "appdata","node_modules","$recycle.bin",".git",".venv","__pycache__"}:
                                deferred.append(entry.path)
                            elif folder in {"users",home.name.casefold(),"downloads","documents","desktop","onedrive"}:
                                pending.appendleft(entry.path)
                            else:
                                pending.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            scanned += 1
                            if term in entry.name.casefold():
                                matches.append(entry.path)
                                if jobs.current.get():
                                    jobs.current.get().paths = tuple(matches)
                                if len(matches) >= 50:
                                    reason = "50 match limit"
                                    break
                    except OSError:
                        skipped += 1
        except OSError:
            skipped += 1
    matches.sort(key=lambda path: (Path(path).stem.casefold()!=term,
                                   not Path(path).name.casefold().startswith(term), len(path)))
    summary = (f'Found {len(matches)} filename matches for "{name}" among {scanned:,} files. '
               f'Target drives: {", ".join(map(str,roots))}. Skipped {skipped} links or inaccessible entries.')
    if reason:
        summary += " Partial search, stopped at the " + reason + "."
    return {"summary":summary, "paths":matches, "scanned":scanned, "skipped":skipped,
            "truncated":bool(reason), "drives":list(map(str,roots))}


# Package IDs and the only directories Cedar may append to the user's PATH.
CATALOG = {
    "docker": ("Docker.DockerDesktop", "Docker/Docker/Docker Desktop.exe", "Docker/Docker/resources/bin", "docker.exe"),
    "git": ("Git.Git", "Git/git-bash.exe", "Git/cmd", "git.exe"),
    "vscode": ("Microsoft.VisualStudioCode", "Microsoft VS Code/Code.exe", "Microsoft VS Code/bin", "code.cmd"),
}


def add_path(folder):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                        winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
        try:
            value, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            value, kind = "", winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_EXPAND_SZ, winreg.REG_SZ):
            raise ValueError("Unsupported PATH value type.")
        def normalized(part):
            return os.path.normcase(os.path.normpath(os.path.expandvars(part.strip().strip('"'))))
        if normalized(str(folder)) in [normalized(p) for p in value.split(";") if p]:
            return "User PATH already contains " + str(folder)
        updated = value + (";" if value and not value.endswith(";") else "") + str(folder)
        winreg.SetValueEx(key, "Path", 0, kind, updated)
        if winreg.QueryValueEx(key, "Path")[0] != updated:
            raise OSError("Could not verify the new PATH.")
    ctypes.windll.user32.SendMessageTimeoutW(0xffff, 0x001A, 0, "Environment", 2, 2000, None)
    return "Added " + str(folder) + " to user PATH. Open a new terminal."


def apply_package(key, operations):
    package, exe, binary, command = CATALOG[key]
    roots = [Path(os.environ["ProgramFiles"]), Path(os.environ["LOCALAPPDATA"]) / "Programs"]
    def locate():
        return next((root for root in roots if (root / exe).is_file()), None)
    root = locate()
    results = []
    if "install" in operations and not root:
        winget = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WindowsApps/winget.exe"
        if not winget.is_file():
            raise ValueError("Windows App Installer (WinGet) is unavailable.")
        try:
            result = subprocess.run([str(winget), "install", "--exact", "--id", package,
                                     "--source", "winget", "--disable-interactivity"],
                                    capture_output=True, timeout=900, shell=False)
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("WinGet timed out. Check installation status before retrying.") from error
        root = locate()
        if result.returncode or not root:
            raise RuntimeError(f"WinGet returned {result.returncode}. Installation unverified. Check installer prompts and prerequisites.")
        results.append("Verified installation of " + package)
    if not root:
        raise ValueError("No installation found in standard folders for " + package)
    results.append("Located " + str(root / exe))
    if "path" in operations:
        if not (root / binary / command).is_file():
            raise ValueError("CLI executable missing. PATH was not changed.")
        results.append(add_path(root / binary))
    if "open" in operations:
        subprocess.Popen([str(root / exe)], shell=False)
        results.append("Launch requested. Application readiness has not been verified.")
    return {"message":"\n".join(results)}


def manage_app(app, actions):
    key = app.lower().replace(" ", "").replace("dockerdesktop", "docker").replace("visualstudiocode","vscode")
    ops = {part.strip().lower() for part in actions.split(",")}
    if key not in CATALOG or not ops or not ops <= {"install","path","open"}:
        raise ValueError("Supported apps: Docker Desktop, Git, VS Code. Actions: install, path, open.")
    labels = {"install":"install via WinGet", "path":"add CLI folder to user PATH", "open":"launch"}
    label = CATALOG[key][0] + " — " + ", ".join(labels[k] for k in labels if k in ops)
    return approvals.queue("system", label, lambda: apply_package(key, ops))
