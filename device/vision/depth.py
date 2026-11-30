"""
depth.py - Rough depth from a single camera image (Depth Anything V2 Small).

The model gives *relative* depth: it can tell which things are nearer than
others, but not how many metres away they are. We turn its output into a
"closeness" map from 0 (far) to 1 (near) for each frame. Theia only uses this
for ordering and for "close" / "a bit farther", never for distances.

The model (about 100 MB) is downloaded once from Hugging Face on the first
run, then loaded from the local cache, so it works offline after that.
"""

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from transformers import AutoImageProcessor, AutoModelForDepthEstimation

import config


class DepthEstimator:
    def __init__(self, device: str) -> None:
        self.device = device
        processor = AutoImageProcessor.from_pretrained(config.DEPTH_MODEL)
        self.model = AutoModelForDepthEstimation.from_pretrained(config.DEPTH_MODEL)
        # Only the colour normalisation is taken from the processor; resizing
        # is done in estimate() so we can choose a smaller, faster input.
        self.mean = torch.tensor(processor.image_mean, device=device).view(3, 1, 1)
        self.std = torch.tensor(processor.image_std, device=device).view(3, 1, 1)
        # Half precision on the GPU: about twice as fast and half the VRAM,
        # which matters on a 4 GB card that also runs YOLO.
        self.dtype = torch.float16 if device == "cuda" else torch.float32
        self.model.to(device=device, dtype=self.dtype).eval()

    @torch.inference_mode()
    def estimate(self, frame_bgr: np.ndarray) -> np.ndarray:
        """Return a closeness map the size of the frame, values 0..1 (1 = near)."""
        height, width = frame_bgr.shape[:2]

        # Shrink the frame before the model sees it: fewer pixels = faster.
        # The model works on 14x14 patches, so both sides must be multiples of 14.
        in_h = config.DEPTH_INPUT_HEIGHT
        in_w = round(in_h * width / height / 14) * 14
        small = cv2.resize(frame_bgr, (in_w, in_h), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)  # model expects RGB

        # Same normalisation the model was trained with (ImageNet mean/std).
        pixels = torch.from_numpy(rgb).to(self.device).permute(2, 0, 1).float() / 255
        pixels = (pixels - self.mean) / self.std
        pixels = pixels[None].to(self.dtype)  # add the batch dimension

        # Depth Anything outputs inverse depth: bigger value = nearer.
        raw = self.model(pixel_values=pixels).predicted_depth.float()  # (1, h, w)

        # Scale each frame to 0..1. Percentiles instead of min/max so a few
        # odd pixels don't stretch the scale.
        low = torch.quantile(raw.flatten(), 0.02)
        high = torch.quantile(raw.flatten(), 0.98)
        closeness = ((raw - low) / (high - low + 1e-6)).clamp(0, 1)

        closeness = F.interpolate(closeness[None], size=(height, width),
                                  mode="bilinear", align_corners=False)
        return closeness[0, 0].cpu().numpy()

