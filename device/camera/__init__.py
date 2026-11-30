"""
camera package - everything related to getting frames from the webcam.

Re-exporting Camera here lets other code write:
    from camera import Camera
instead of:
    from camera.camera_manager import Camera
"""

from camera.camera_manager import Camera

__all__ = ["Camera"]
