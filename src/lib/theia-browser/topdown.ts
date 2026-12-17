/**
 * A bird's-eye view of the scene, a port of device/display/topdown.py.
 *
 * The user is the dot at the bottom. The fan above them is what the camera
 * sees: objects on the left of the image are drawn to the left, and nearer
 * objects (by depth) are drawn closer to the user. Like a car's parking
 * display, it is a picture of where things are, not a measurement.
 */
import { CAMERA_FOV_DEG, CLOSE_HEIGHT_RATIO } from "./config";
import type { SceneObject } from "./scene";

// Same colours as the laptop window.
export const GREEN = "#00c800";
export const ORANGE = "#ffa500";
export const RED = "#ff2020";

export const MARGIN = 24; // pixels kept free around the fan
export const HEADER = 48; // space at the top for the title
const NEAREST = 0.1; // nearest objects are drawn this fraction of the way out

/** Red = coming closer, orange = close, green = everything else. */
export function urgencyColour(o: Pick<SceneObject, "approaching" | "nearness">): string {
  if (o.approaching) return RED;
  if (o.nearness === "close") return ORANGE;
  return GREEN;
}

/** The user's position, the fan's sideways and forward size, and half the view angle. */
export function fanGeometry(width: number, height: number) {
  const halfFov = ((CAMERA_FOV_DEG / 2) * Math.PI) / 180;
  const user = { x: width / 2, y: height - MARGIN };
  const side = (width / 2 - MARGIN) / Math.sin(halfFov);
  const forward = height - MARGIN - HEADER;
  return { user, side, forward, halfFov };
}

/**
 * Where an object goes on the panel.
 * offset: -1 (left edge of the image) .. 1 (right edge)
 * closeness: 0 (far) .. 1 (near)
 */
export function mapPoint(offset: number, closeness: number, width: number, height: number) {
  const { user, side, forward, halfFov } = fanGeometry(width, height);
  const angle = offset * halfFov; // 0 = straight ahead
  const distance = NEAREST + (1 - closeness) * (1 - NEAREST);
  return {
    x: user.x + distance * side * Math.sin(angle),
    y: user.y - distance * forward * Math.cos(angle),
  };
}

/** Depth closeness, or a guess from box height when depth is not ready yet. */
export function closenessOrGuess(o: Pick<SceneObject, "closeness" | "box">): number {
  if (o.closeness !== null) return o.closeness;
  return Math.min(1, (o.box[3] - o.box[1]) / CLOSE_HEIGHT_RATIO);
}

/** Box centre as -1 (left) .. 1 (right). */
export function offsetOf(o: Pick<SceneObject, "box">): number {
  return o.box[0] + o.box[2] - 1;
}
