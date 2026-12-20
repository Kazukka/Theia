"""
pipeline.py - What Theia does with every camera frame.

Shared by the desktop app (main.py) and the web server (server/), so both
behave exactly the same:

  1. Can we see at all? (too dark, lens covered) -> say so
  2. Depth every few frames, detection and tracking every frame
  3. Warnings (and, if switched on, descriptions) from the announcer
  4. "Tell me when you see..." from the watcher

Models are loaded once in Models and shared; a Pipeline holds the state of
one user's view (what has been seen and said), so the web server makes a new
Pipeline for every visitor.
"""

import numpy as np

import config
from alerts.announcer import Announcer
from alerts.view_monitor import ViewMonitor
from alerts.watcher import Watcher
from vision.detector import Detector
from vision.view_check import check_view
from world_state import Scene, WorldState


class Models:
    """The vision models, loaded once (they take a few seconds and GPU memory)."""

    def __init__(self) -> None:
        print("Loading the detection model...")
        self.detector = Detector()
        print(f"Detection running on: {self.detector.device}")
        self.depth = None
        if config.DEPTH_ENABLED:
            print("Loading the depth model...")
            # Imported here so the app still starts without depth installed
            # when DEPTH_ENABLED is False.
            from vision.depth import DepthEstimator
            self.depth = DepthEstimator(self.detector.device)


class Pipeline:
    def __init__(self, models: Models, speaker, log=print) -> None:
        self.models = models
        self.speaker = speaker
        self.log = log
        self.world = WorldState()
        self.announcer = Announcer()
        self.watcher = Watcher()   # the companion sets what to look out for
        self.view = ViewMonitor()
        self.closeness_map = None  # latest depth result, reused between depth runs
        self.frame_count = 0

    def process(self, frame: np.ndarray, user_talking: bool = False) -> Scene:
        """Handle one camera frame; speaks warnings and descriptions. Returns the scene."""
        # --- Can we see at all? ---
        message = self.view.update(check_view(frame))
        if message:
            self.log(f"Theia: {message}")
            self.speaker.alert(message)

        # --- Detection and depth ---
        if self.models.depth is not None and self.frame_count % config.DEPTH_EVERY_N_FRAMES == 0:
            self.closeness_map = self.models.depth.estimate(frame)
        if self.frame_count % config.DETECT_EVERY_N_FRAMES == 0:
            height, width = frame.shape[:2]
            self.world.update(self.models.detector.detect(frame), width, height,
                              self.closeness_map, frame=frame)
        self.frame_count += 1
        scene = self.world.snapshot()

        # --- Speech: only describe the scene while the view is usable ---
        if self.view.can_see:
            for utterance in self.announcer.update(scene):
                self.log(f"Theia: {utterance.text}")
                if utterance.hazard:
                    self.speaker.alert(utterance.text)   # hazards always get through
                elif not user_talking:
                    self.speaker.say(utterance.text)     # don't talk over the user
            # "Tell me when you see...": said once, after any warning.
            found = self.watcher.check(scene)
            if found:
                self.log(f"Theia: {found}")
                self.speaker.say(found)
        return scene
