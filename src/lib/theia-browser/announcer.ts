/**
 * Decides what Theia says about the scene, and when. Ported from
 * device/alerts/announcer.py and device/alerts/view_monitor.py; no language
 * model is involved, so warnings are fast and predictable.
 *
 * Hazards first (something moving towards the user, or an obstacle close and
 * ahead), at most one per update; they interrupt other speech. In quiet mode
 * (announceNew = false, the default) that is all. Otherwise each object is
 * announced once, after CONFIRM_S, and the same kind of thing not again for
 * SAME_KIND_COOLDOWN_S.
 */

import {
  ANNOUNCE_GAP_S,
  ANNOUNCE_NEW_OBJECTS,
  CLOSE_REPEAT_S,
  CONFIRM_S,
  HAZARD_COOLDOWN_S,
  SAME_KIND_COOLDOWN_S,
  TRACK_FORGET_S,
  VIEW_PROBLEM_S,
} from "./config";
import * as persona from "./persona";
import type { Scene, SceneObject } from "./scene";
import { BACKGROUND, MOVERS, OBSTACLES } from "./vocabulary";

export interface Utterance {
  text: string;
  hazard: boolean; // true = interrupt whatever is being said
}

export const isComing = (o: SceneObject) => o.approaching && MOVERS.has(o.label);

export const isHazard = (o: SceneObject) =>
  isComing(o) || (o.nearness === "close" && o.position === "ahead" && OBSTACLES.has(o.label));

export function hazardText(o: SceneObject): string {
  return isComing(o)
    ? persona.hazardApproaching(o.label, o.position)
    : persona.hazardCloseAhead(o.label);
}

export class Announcer {
  private firstSeen = new Map<number, number>();
  private lastSeen = new Map<number, number>();
  private announced = new Set<number>();
  private lastHazard = new Map<number, number>();
  private lastKind = new Map<string, number>();
  private lastClose = new Map<string, number>();
  private lastNormal = -Infinity;

  constructor(
    private pick = persona.randomPick,
    public announceNew = ANNOUNCE_NEW_OBJECTS,
  ) {}

  update(scene: Scene, now: number): Utterance[] {
    const tracked = scene.objects;
    for (const o of tracked) {
      if (!this.firstSeen.has(o.trackId)) this.firstSeen.set(o.trackId, now);
      this.lastSeen.set(o.trackId, now);
    }
    this.forget(now);

    const said: Utterance[] = [];
    const hazard = this.pickHazard(tracked, now);
    if (hazard) {
      said.push({ text: hazardText(hazard), hazard: true });
      this.lastHazard.set(hazard.trackId, now);
      if (!isComing(hazard)) this.lastClose.set(hazard.label, now);
      this.announced.add(hazard.trackId);
      this.lastKind.set(hazard.label, now);
    }

    if (!this.announceNew) {
      // Quiet mode: hazards only. Mark what's here, so switching descriptions
      // on later doesn't list everything at once.
      for (const o of tracked) this.announced.add(o.trackId);
      return said;
    }
    const fresh = this.pickNew(tracked, now);
    if (fresh.length && now - this.lastNormal >= ANNOUNCE_GAP_S) {
      const items = fresh.map((o) => ({
        label: o.label,
        position: o.position,
        appearance: o.appearance,
      }));
      said.push({ text: persona.describeNew(items, this.pick), hazard: false });
      this.lastNormal = now;
      for (const o of fresh) {
        this.announced.add(o.trackId);
        this.lastKind.set(o.label, now);
      }
    }
    return said;
  }

  private pickHazard(tracked: SceneObject[], now: number): SceneObject | null {
    const ready = tracked.filter(
      (o) =>
        isHazard(o) &&
        now - (this.lastHazard.get(o.trackId) ?? -Infinity) >= HAZARD_COOLDOWN_S &&
        (isComing(o) || now - (this.lastClose.get(o.label) ?? -Infinity) >= CLOSE_REPEAT_S),
    );
    if (!ready.length) return null;
    // Coming towards the user beats merely close; then the nearest.
    return ready.reduce((best, o) => {
      const a = [Number(isComing(o)), o.closeness ?? 0];
      const b = [Number(isComing(best)), best.closeness ?? 0];
      return a[0]! > b[0]! || (a[0] === b[0] && a[1]! > b[1]!) ? o : best;
    });
  }

  private pickNew(tracked: SceneObject[], now: number): SceneObject[] {
    const fresh: SceneObject[] = [];
    for (const o of tracked) {
      if (this.announced.has(o.trackId) || BACKGROUND.has(o.label)) continue;
      if (now - (this.firstSeen.get(o.trackId) ?? now) < CONFIRM_S) continue;
      if (now - (this.lastKind.get(o.label) ?? -Infinity) < SAME_KIND_COOLDOWN_S) {
        this.announced.add(o.trackId); // the same kind was just mentioned
        continue;
      }
      fresh.push(o);
    }
    return fresh;
  }

  private forget(now: number): void {
    for (const [id, seen] of this.lastSeen) {
      if (now - seen <= TRACK_FORGET_S) continue;
      this.firstSeen.delete(id);
      this.lastSeen.delete(id);
      this.lastHazard.delete(id);
      this.announced.delete(id);
    }
  }
}

export type ViewStatus = "ok" | "dark" | "blocked";

/** Says when the camera can't see, and when it can again (after VIEW_PROBLEM_S either way). */
export class ViewMonitor {
  private reported: ViewStatus = "ok";
  private candidate: ViewStatus = "ok";
  private candidateSince = 0;

  update(status: ViewStatus, now: number): string | null {
    if (status !== this.candidate) {
      this.candidate = status;
      this.candidateSince = now;
    }
    if (this.candidate === this.reported || now - this.candidateSince < VIEW_PROBLEM_S) return null;
    this.reported = this.candidate;
    if (this.reported === "dark") return persona.TOO_DARK;
    if (this.reported === "blocked") return persona.BLOCKED;
    return persona.VIEW_OK;
  }

  get canSee(): boolean {
    return this.reported === "ok";
  }
}
