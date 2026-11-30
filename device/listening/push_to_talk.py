"""
push_to_talk.py - Hold the talk key (Space) to speak to Theia.

OpenCV only reports key presses, not releases, so it can't tell how long a
key is held. pynput can, but it hears keys in every window, so we only react
while Theia's own window is in front.
"""

import ctypes

from pynput import keyboard

import config


def theia_window_in_front() -> bool:
    user32 = ctypes.windll.user32
    handle = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(handle)
    title = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(handle, title, length + 1)
    return title.value == config.WINDOW_NAME


class PushToTalk:
    """Calls on_start when the talk key goes down and on_stop when it comes up."""

    def __init__(self, on_start, on_stop) -> None:
        self.on_start = on_start
        self.on_stop = on_stop
        self.held = False
        self.listener = keyboard.Listener(on_press=self._press, on_release=self._release)

    def start(self) -> None:
        self.listener.start()

    def close(self) -> None:
        self.listener.stop()

    def _press(self, key) -> None:
        # Holding a key repeats the press event, so only react to the first one.
        if key == keyboard.Key.space and not self.held and theia_window_in_front():
            self.held = True
            self.on_start()

    def _release(self, key) -> None:
        if key == keyboard.Key.space and self.held:
            self.held = False
            self.on_stop()
