/**
 * The picture of "what is in front of the camera right now", ported from
 * device/world_state/state.py and device/vision/describe.py.
 *
 * The browser has no ByteTrack, so a small tracker gives each object an ID
 * that stays the same across frames: a new detection takes over the track
 * of the same kind of thing whose box overlaps it most.
 *
 * Boxes are fractions of the frame (0..1), so "left third" and "taller than
 * half the frame" work whatever the camera's resolution.
 */

import {
  APPROACH_GROWTH,
  APPROACH_WINDOW_S,
  CLOSE_HEIGHT_RATIO,
  DEPTH_CLOSE,
  DEPTH_MIN_HEIGHT_RATIO,
  SMOOTHING,
  TRACK_FORGET_S,
  TRACK_MATCH_IOU,
} from "./config";
import type { Position } from "./persona";

export type Box = [number, number, number, number]; // x1, y1, x2, y2 as fractions of the frame

/** What the vision worker found in one frame. */
export interface Detection {
  label: string;
  confidence: number;
  box: Box;
  closeness: number | null; // 0 far .. 1 near (depth), null without depth
  appearance: string | null; // people only, e.g. "in a red top"
}

export interface SceneObject {
  trackId: number;
  label: string;
  confidence: number;
  box: Box; // smoothed
  closeness: number | null;
  position: Position;
  nearness: "close" | "a bit farther";
  approaching: boolean;
  appearance: string | null;
}

export interface Scene {
  objects: SceneObject[];
  updatedAt: number; // seconds, 0 = never
}

export function position(box: Box): Position {
  const centre = (box[0] + box[2]) / 2;
  if (centre < 1 / 3) return "to your left";
  if (centre > 2 / 3) return "to your right";
  return "ahead";
}

export function nearness(box: Box, closeness: number | null): "close" | "a bit farther" {
  const height = box[3] - box[1];
  if (height >= CLOSE_HEIGHT_RATIO) return "close";
  if (closeness !== null && closeness >= DEPTH_CLOSE && height >= DEPTH_MIN_HEIGHT_RATIO)
    return "close";
  return "a bit farther";
}

export function area(box: Box): number {
  return Math.max(0, box[2] - box[0]) * Math.max(0, box[3] - box[1]);
}

export function iou(a: Box, b: Box): number {
  const w = Math.min(a[2], b[2]) - Math.max(a[0], b[0]);
  const h = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
  if (w <= 0 || h <= 0) return 0;
  const inter = w * h;
  return inter / (area(a) + area(b) - inter);
}

interface Track {
  id: number;
  label: string;
  rawBox: Box;
  box: Box; // smoothed
  closeness: number | null; // smoothed
  lastSeen: number;
  areas: [number, number][]; // (time, raw area) over the approach window
}

export class World {
  private tracks = new Map<number, Track>();
  private nextId = 1;
  private scene: Scene = { objects: [], updatedAt: 0 };

  /** now in seconds (performance.now() / 1000). */
  update(detections: Detection[], now: number): Scene {
    const ids = this.match(detections);
    const objects: SceneObject[] = detections.map((d, i) => {
      let track = this.tracks.get(ids[i] ?? 0);
      if (!track) {
        track = {
          id: this.nextId++,
          label: d.label,
          rawBox: d.box,
          box: [...d.box] as Box,
          closeness: d.closeness,
          lastSeen: now,
          areas: [],
        };
        this.tracks.set(track.id, track);
      } else {
        // Moving average: new = old + SMOOTHING * (measured - old).
        track.box = track.box.map((o, k) => o + SMOOTHING * (d.box[k]! - o)) as Box;
        track.closeness =
          d.closeness === null || track.closeness === null
            ? d.closeness
            : track.closeness + SMOOTHING * (d.closeness - track.closeness);
      }
      track.rawBox = d.box;
      track.lastSeen = now;
      const approaching = this.recordAndCheck(track, d.box, now);
      return {
        trackId: track.id,
        label: d.label,
        confidence: d.confidence,
        box: track.box,
        closeness: track.closeness,
        position: position(track.box),
        nearness: nearness(track.box, track.closeness),
        approaching,
        appearance: d.appearance,
      };
    });
    for (const [id, track] of this.tracks) {
      if (now - track.lastSeen > TRACK_FORGET_S) this.tracks.delete(id);
    }
    this.scene = { objects, updatedAt: now };
    return this.scene;
  }

  snapshot(): Scene {
    return this.scene;
  }

  reset(): void {
    this.tracks.clear();
    this.scene = { objects: [], updatedAt: 0 };
  }

  /** Track id for each detection (0 = new), best overlaps first, each track used once. */
  private match(detections: Detection[]): number[] {
    const pairs: [number, number, number][] = []; // overlap, detection index, track id
    detections.forEach((d, i) => {
      for (const track of this.tracks.values()) {
        if (track.label !== d.label) continue;
        const overlap = iou(track.rawBox, d.box);
        if (overlap >= TRACK_MATCH_IOU) pairs.push([overlap, i, track.id]);
      }
    });
    pairs.sort((a, b) => b[0] - a[0]);
    const ids = detections.map(() => 0);
    const used = new Set<number>();
    for (const [, i, id] of pairs) {
      if (ids[i] || used.has(id)) continue;
      ids[i] = id;
      used.add(id);
    }
    return ids;
  }

  /** Is the box growing fast enough to count as coming closer? Uses raw boxes, never delayed by smoothing. */
  private recordAndCheck(track: Track, box: Box, now: number): boolean {
    track.areas.push([now, area(box)]);
    while (track.areas.length && now - track.areas[0]![0] > APPROACH_WINDOW_S) track.areas.shift();
    const [oldestTime, oldestArea] = track.areas[0]!;
    // At least half a window of history, so one noisy frame can't look like a jump.
    if (now - oldestTime < APPROACH_WINDOW_S / 2 || oldestArea === 0) return false;
    return track.areas[track.areas.length - 1]![1] / oldestArea >= APPROACH_GROWTH;
  }
}
