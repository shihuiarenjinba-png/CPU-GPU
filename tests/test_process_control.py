import os
import unittest
from unittest.mock import Mock

from process_control import request_graceful_close


class FakeProcess:
    def __init__(self, name="app.exe", created=123.0, running=True):
        self._name, self._created, self._running = name, created, running

    def name(self): return self._name
    def create_time(self): return self._created
    def is_running(self): return self._running


class ProcessControlTests(unittest.TestCase):
    def request(self, **kwargs):
        return request_graceful_close(999999, "app.exe", 123.0,
            process_factory=lambda _: FakeProcess(), is_windows=True, **kwargs)

    def test_close_requires_a_visible_window_and_never_force_kills(self):
        sent = []
        status, _ = self.request(window_finder=lambda _: [11],
                                 post_close=lambda hwnd: sent.append(hwnd) or True,
                                 wait_seconds=0)
        self.assertEqual(status, "requested")
        self.assertEqual(sent, [11])

    def test_no_window_means_no_action(self):
        sent = []
        status, _ = self.request(window_finder=lambda _: [],
                                 post_close=lambda hwnd: sent.append(hwnd) or True)
        self.assertEqual(status, "no_window")
        self.assertEqual(sent, [])

    def test_name_and_creation_time_must_still_match(self):
        status, _ = request_graceful_close(999999, "app.exe", 123,
            process_factory=lambda _: FakeProcess(name="other.exe"),
            is_windows=True, window_finder=lambda _: [11])
        self.assertEqual(status, "changed")

    def test_protected_system_and_monitor_processes_are_refused(self):
        for pid, name in ((4, "app.exe"), (999999, "explorer.exe"),
                          (999999, "CPU_GPU_Monitor.exe")):
            status, _ = request_graceful_close(pid, name, 123,
                process_factory=lambda _: FakeProcess(name=name),
                is_windows=True, window_finder=lambda _: [11])
            self.assertEqual(status, "protected")


if __name__ == "__main__":
    unittest.main()
