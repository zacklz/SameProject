"""Zero-popup silent background daemon management for macOS and Windows."""

import json
import os
from pathlib import Path
import plistlib
import re
import signal
import subprocess
import sys
import time


LAUNCHD_LABEL = "com.sameproject.watch"
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WIN_RUN_NAME = "SameProjectWatch"


def cli_script_path():
    return Path(__file__).resolve().with_name("sameproject.py")


def daemon_log_path(state_root):
    return Path(state_root).expanduser().resolve() / "watch.log"


def daemon_pid_path(state_root):
    return Path(state_root).expanduser().resolve() / "daemon.pid"


def mac_plist_path():
    return Path.home() / "Library/LaunchAgents" / f"{LAUNCHD_LABEL}.plist"


def windows_pythonw():
    exe = Path(sys.executable)
    candidate = exe.with_name("pythonw.exe")
    return str(candidate) if candidate.is_file() else str(exe)


def clean_daemon_env(base_env=None):
    """Return a clean environment stripped of IDE/harness Python shims (e.g. WorkBuddy safe-delete)."""
    source = os.environ if base_env is None else base_env
    cleaned = {}
    for key, value in source.items():
        upper = key.upper()
        if upper in {"PYTHONPATH", "PYTHONSTARTUP", "PYTHONHOME"}:
            continue
        if upper.startswith(("CODEBUDDY_SAFE_DELETE", "GENIE_SAFE_DELETE", "SAFE_DELETE_")):
            continue
        cleaned[key] = value
    return cleaned


def mac_app_launcher_path():
    candidate = Path.home() / "Applications/SameProject.app/Contents/MacOS/SameProject"
    return candidate if candidate.is_file() else None


def daemon_command(state_root, *, poll=1.0, debounce=1.5, interval=20.0):
    state = Path(state_root).expanduser().resolve()
    cli = cli_script_path()
    if os.name == "nt":
        python_exe = windows_pythonw()
    elif sys.platform == "darwin" and mac_app_launcher_path() is not None:
        python_exe = str(mac_app_launcher_path())
    else:
        python_exe = sys.executable
    return [
        python_exe, "-E", str(cli), "watch", "--all-projects",
        "--state", str(state),
        "--poll", str(poll),
        "--debounce", str(debounce),
        "--interval", str(interval),
        "--log-file", str(daemon_log_path(state)),
    ]


def build_mac_plist(state_root, *, poll=1.0, debounce=1.5, interval=20.0):
    state = Path(state_root).expanduser().resolve()
    log = str(daemon_log_path(state))
    plist = {
        "Label": LAUNCHD_LABEL,
        "ProgramArguments": daemon_command(state, poll=poll, debounce=debounce, interval=interval),
        "RunAtLoad": True,
        "KeepAlive": True,
        "ProcessType": "Background",
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "WorkingDirectory": str(state),
    }
    if mac_app_launcher_path() is not None:
        plist["AssociatedBundleIdentifiers"] = LAUNCHD_LABEL
    return plist


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        res = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return str(pid) in res.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _stop_pid_file(pid_file):
    if not pid_file.is_file():
        return False
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pid_file.unlink(missing_ok=True)
        return False
    stopped = False
    if _pid_alive(pid):
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            stopped = True
        else:
            try:
                os.kill(pid, signal.SIGTERM)
                stopped = True
            except OSError:
                pass
    pid_file.unlink(missing_ok=True)
    return stopped


def _parse_launchctl_print(output):
    state_match = re.search(r"^\s*state\s*=\s*(\S+)", output, re.M)
    pid_match = re.search(r"^\s*pid\s*=\s*(\d+)", output, re.M)
    state_str = state_match.group(1) if state_match else None
    pid = int(pid_match.group(1)) if pid_match else None
    running = (state_str == "running") or (pid is not None)
    return {"loaded": True, "running": running, "pid": pid, "launchd_state": state_str}


def _mac_launchd_info(uid=None):
    uid = os.getuid() if uid is None else uid
    target = f"gui/{uid}/{LAUNCHD_LABEL}"
    res = subprocess.run(["launchctl", "print", target], capture_output=True, text=True, check=False)
    if res.returncode == 0 and res.stdout:
        return _parse_launchctl_print(res.stdout)
    # Fallback 1: direct label query
    lbl = subprocess.run(["launchctl", "list", LAUNCHD_LABEL], capture_output=True, text=True, check=False)
    if lbl.returncode == 0 and lbl.stdout:
        pid_m = re.search(r'"PID"\s*=\s*(\d+)', lbl.stdout)
        pid = int(pid_m.group(1)) if pid_m else None
        return {"loaded": True, "running": pid is not None, "pid": pid, "launchd_state": "running" if pid else "loaded"}
    # Fallback 2: full launchctl list
    lst = subprocess.run(["launchctl", "list"], capture_output=True, text=True, check=False)
    running_line = next((ln for ln in lst.stdout.splitlines() if LAUNCHD_LABEL in ln), None)
    if running_line:
        parts = running_line.split()
        pid = int(parts[0]) if parts and parts[0].isdigit() else None
        return {"loaded": True, "running": pid is not None, "pid": pid, "launchd_state": "running" if pid else "loaded"}
    return {"loaded": False, "running": False, "pid": None, "launchd_state": None}


def _companion_cloudstorage_warnings(state_root):
    if sys.platform != "darwin":
        return []
    projects_dir = Path(state_root).expanduser().resolve() / "projects"
    if not projects_dir.is_dir():
        return []
    cloud_sources = []
    for entry in sorted(projects_dir.iterdir()):
        binding_file = entry / "binding.json"
        if entry.name.startswith(".") or not binding_file.is_file():
            continue
        try:
            binding = json.loads(binding_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        src = binding.get("companion_source")
        if binding.get("companion") and isinstance(src, str) and "/Library/CloudStorage/" in src:
            cloud_sources.append(f"{binding.get('project', entry.name)} ({src})")
    if not cloud_sources:
        return []
    return [
        f"macOS LaunchAgent accesses CloudStorage companion source(s): {', '.join(cloud_sources)}. "
        f"If watch.log reports PermissionError, grant Full Disk Access to '{sys.executable}' in "
        f"System Settings -> Privacy & Security and run 'sameproject.py daemon restart'."
    ]


def _start_windows_detached(state, *, poll=1.0, debounce=1.5, interval=20.0):
    cmd = daemon_command(state, poll=poll, debounce=debounce, interval=interval)
    pid_file = daemon_pid_path(state)
    _stop_pid_file(pid_file)
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(
        cmd, cwd=str(state), env=clean_daemon_env(), stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
    )
    pid_file.write_text(str(proc.pid), encoding="utf-8")
    return proc.pid, cmd


def start_daemon(state_root, *, poll=1.0, debounce=1.5, interval=20.0):
    """Start the silent background watcher for the current session without modifying OS autostart registry."""
    state = Path(state_root).expanduser().resolve()
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    log_file = daemon_log_path(state)
    if os.name == "nt":
        pid, cmd = _start_windows_detached(state, poll=poll, debounce=debounce, interval=interval)
        return {
            "status": "started", "platform": "windows", "autostart": False,
            "pid": pid, "executable": cmd[0], "log_file": str(log_file),
        }
    return install_daemon(state, poll=poll, debounce=debounce, interval=interval, autostart=False)


def stop_daemon(state_root):
    """Stop the running background watcher without removing project bindings."""
    state = Path(state_root).expanduser().resolve()
    if sys.platform == "darwin":
        plist_file = mac_plist_path()
        uid = os.getuid()
        subprocess.run(["launchctl", "bootout", f"gui/{uid}/{LAUNCHD_LABEL}"], capture_output=True, check=False)
        subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(plist_file)], capture_output=True, check=False)
        return {"status": "stopped", "platform": "macos"}
    if os.name == "nt":
        stopped = _stop_pid_file(daemon_pid_path(state))
        return {"status": "stopped", "platform": "windows", "stopped": stopped}
    stopped = _stop_pid_file(daemon_pid_path(state))
    return {"status": "stopped", "platform": sys.platform, "stopped": stopped}


def install_daemon(state_root, *, poll=1.0, debounce=1.5, interval=20.0, autostart=True):
    state = Path(state_root).expanduser().resolve()
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    log_file = daemon_log_path(state)

    if sys.platform == "darwin":
        plist_file = mac_plist_path()
        plist_file.parent.mkdir(parents=True, exist_ok=True)
        if plist_file.is_symlink():
            raise ValueError(f"Refusing to write through symlink: {plist_file}")
        data = build_mac_plist(state, poll=poll, debounce=debounce, interval=interval)
        data["RunAtLoad"] = bool(autostart)
        plist_file.write_bytes(plistlib.dumps(data))
        uid = os.getuid()
        service_target = f"gui/{uid}/{LAUNCHD_LABEL}"
        subprocess.run(["launchctl", "bootout", service_target], capture_output=True, check=False)
        subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(plist_file)], capture_output=True, check=False)
        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline and _mac_launchd_info(uid)["loaded"]:
            time.sleep(0.15)
        boot = subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(plist_file)], capture_output=True, text=True)
        if boot.returncode != 0:
            time.sleep(0.5)
            info = _mac_launchd_info(uid)
            if not info["loaded"]:
                boot = subprocess.run(
                    ["launchctl", "bootstrap", f"gui/{uid}", str(plist_file)], capture_output=True, text=True,
                )
            info = _mac_launchd_info(uid)
            if boot.returncode != 0 and not info["loaded"]:
                detail = (boot.stderr or boot.stdout or f"exit {boot.returncode}").strip()
                raise OSError(f"launchctl bootstrap failed: {detail}")
        subprocess.run(["launchctl", "kickstart", "-k", service_target], capture_output=True, check=False)
        info = _mac_launchd_info(uid)
        result = {
            "status": "installed", "platform": "macos", "label": LAUNCHD_LABEL, "autostart": bool(autostart),
            "running": info["running"], "pid": info["pid"],
            "plist": str(plist_file), "log_file": str(log_file),
        }
        warnings = _companion_cloudstorage_warnings(state)
        if warnings:
            result["warnings"] = warnings
        return result

    if os.name == "nt":
        pid, cmd = _start_windows_detached(state, poll=poll, debounce=debounce, interval=interval)
        autostart_result = False
        warning = None
        if autostart:
            import winreg

            cmdline = subprocess.list2cmdline(cmd)
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key, WIN_RUN_NAME, 0, winreg.REG_SZ, cmdline)
                autostart_result = f"HKCU\\{WIN_RUN_KEY}\\{WIN_RUN_NAME}"
            except OSError as error:
                autostart_result = "blocked"
                warning = (
                    f"Autostart registry entry was blocked ({error}); background watcher is still running "
                    f"for this session. Use 'sameproject.py daemon start' to run without touching startup registry."
                )
        result = {
            "status": "installed" if autostart else "started", "platform": "windows",
            "autostart": autostart_result, "pid": pid, "executable": cmd[0], "log_file": str(log_file),
        }
        if warning:
            result["warning"] = warning
        return result

    # Linux fallback: detached background process + systemd user unit file
    unit_dir = Path.home() / ".config/systemd/user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit_file = unit_dir / "sameproject-watch.service"
    cmd_str = " ".join(f'"{part}"' for part in daemon_command(state, poll=poll, debounce=debounce, interval=interval))
    unit_file.write_text(
        f"[Unit]\nDescription=SameProject Background Watcher\nAfter=network-online.target\n\n"
        f"[Service]\nExecStart={cmd_str}\nRestart=always\nRestartSec=5\n\n"
        f"[Install]\nWantedBy=default.target\n",
        encoding="utf-8",
    )
    return {"status": "installed", "platform": sys.platform, "unit_file": str(unit_file), "log_file": str(log_file)}


def restart_daemon(state_root, *, poll=1.0, debounce=1.5, interval=20.0, autostart=True):
    result = install_daemon(state_root, poll=poll, debounce=debounce, interval=interval, autostart=autostart)
    return {**result, "status": "restarted"}


def uninstall_daemon(state_root):
    state = Path(state_root).expanduser().resolve()
    if sys.platform == "darwin":
        plist_file = mac_plist_path()
        uid = os.getuid()
        subprocess.run(["launchctl", "bootout", f"gui/{uid}/{LAUNCHD_LABEL}"], capture_output=True, check=False)
        subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(plist_file)], capture_output=True, check=False)
        removed = False
        if plist_file.exists() and not plist_file.is_symlink():
            plist_file.unlink()
            removed = True
        return {"status": "uninstalled", "platform": "macos", "removed": removed}

    if os.name == "nt":
        import winreg

        stopped = _stop_pid_file(daemon_pid_path(state))
        removed = False
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, WIN_RUN_NAME)
                removed = True
        except FileNotFoundError:
            pass
        return {"status": "uninstalled", "platform": "windows", "stopped": stopped, "removed": removed}

    unit_file = Path.home() / ".config/systemd/user/sameproject-watch.service"
    removed = False
    if unit_file.exists() and not unit_file.is_symlink():
        unit_file.unlink()
        removed = True
    return {"status": "uninstalled", "platform": sys.platform, "removed": removed}


def daemon_status(state_root):
    state = Path(state_root).expanduser().resolve()
    log_file = daemon_log_path(state)
    recent_logs = []
    if log_file.is_file():
        lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
        recent_logs = lines[-10:]

    if sys.platform == "darwin":
        plist_file = mac_plist_path()
        info = _mac_launchd_info()
        result = {
            "installed": plist_file.is_file(), "loaded": info["loaded"],
            "running": info["running"], "pid": info["pid"], "launchd_state": info["launchd_state"],
            "platform": "macos", "plist": str(plist_file), "log_file": str(log_file),
            "recent_logs": recent_logs,
        }
        warnings = _companion_cloudstorage_warnings(state)
        if warnings:
            result["warnings"] = warnings
        return result

    if os.name == "nt":
        import winreg

        installed = False
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_READ) as key:
                winreg.QueryValueEx(key, WIN_RUN_NAME)
                installed = True
        except FileNotFoundError:
            pass
        pid_file = daemon_pid_path(state)
        pid = None
        if pid_file.is_file():
            try:
                candidate = int(pid_file.read_text(encoding="utf-8").strip())
                if _pid_alive(candidate):
                    pid = candidate
            except (OSError, ValueError):
                pass
        return {
            "installed": installed, "running": pid is not None, "pid": pid,
            "platform": "windows", "log_file": str(log_file), "recent_logs": recent_logs,
        }

    unit_file = Path.home() / ".config/systemd/user/sameproject-watch.service"
    return {
        "installed": unit_file.is_file(), "running": False, "platform": sys.platform,
        "unit_file": str(unit_file), "log_file": str(log_file), "recent_logs": recent_logs,
    }
