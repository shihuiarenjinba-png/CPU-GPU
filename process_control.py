"""Ask a selected desktop app to close gracefully; never force-kill it."""
from __future__ import annotations

import ctypes
import os
import time

try:
    import psutil
except ImportError:  # pragma: no cover - dependency is declared by the app
    psutil = None

PROTECTED_NAMES = frozenset({
    "system", "system idle process", "registry", "smss.exe", "csrss.exe",
    "wininit.exe", "services.exe", "lsass.exe", "winlogon.exe", "svchost.exe",
    "fontdrvhost.exe", "dwm.exe", "explorer.exe", "cpu_gpu_monitor.exe",
    "ai_pc_performance_monitor.exe", "conhost.exe", "cmd.exe", "powershell.exe",
    "pwsh.exe", "windowsterminal.exe",
})


def visible_windows_for_pid(pid: int) -> list[int]:
    if os.name != "nt":
        return []
    user32 = ctypes.windll.user32
    found: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def visit(hwnd, _):
        owner = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            found.append(int(hwnd))
        return True

    callback = callback_type(visit)
    if not user32.EnumWindows(callback, None):
        return []
    return found


def request_graceful_close(pid: int, expected_name: str, expected_create_time: float,
                           *, process_factory=None, window_finder=None,
                           post_close=None, wait_seconds: float = 2.0,
                           clock=time.monotonic, sleep=time.sleep,
                           is_windows: bool | None = None) -> tuple[str, str]:
    """Send WM_CLOSE to visible windows only; never call terminate/kill."""
    if not (os.name == "nt" if is_windows is None else bool(is_windows)):
        return "unsupported", "Window close requests are available only on Windows."
    if psutil is None and process_factory is None:
        return "unavailable", "Process inspection is unavailable."
    try:
        pid = int(pid)
        if pid <= 4 or pid == os.getpid():
            return "protected", "This process cannot be closed from the monitor."
        if os.path.basename(expected_name).casefold() in PROTECTED_NAMES:
            return "protected", "Windows and monitor processes are protected."
        make_process = process_factory or psutil.Process
        process = make_process(pid)
        current_name = process.name()
        if current_name.casefold() != os.path.basename(expected_name).casefold():
            return "changed", "The selected process changed; refresh the list and select it again."
        if abs(float(process.create_time()) - float(expected_create_time)) > 0.01:
            return "changed", "The selected process restarted; refresh the list and select it again."
        windows = (window_finder or visible_windows_for_pid)(pid)
        if not windows:
            return "no_window", "No visible app window was found; nothing was closed."
        send = post_close
        if send is None:
            send = lambda hwnd: ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
        sent = sum(bool(send(hwnd)) for hwnd in windows)
        if not sent:
            return "failed", "Windows did not accept the close request."
        deadline = clock() + max(0.0, min(float(wait_seconds), 5.0))
        while clock() < deadline:
            if not process.is_running():
                return "closed", "The app closed normally."
            sleep(0.1)
        return "requested", "Close request sent. The app may still be open or awaiting a save decision."
    except (OSError, ValueError, TypeError, AttributeError,
            psutil.Error if psutil is not None else OSError):
        return "unavailable", "The process could not be safely verified. Nothing was force-closed."
