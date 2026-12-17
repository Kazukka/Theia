import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Check, Eye, Mic, Power, Radio } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Switch } from "@/components/ui/switch";
import type { VoiceEngine } from "@/lib/theia-browser/config";
import type { DemoStatus, Part, PartProgress, TheiaBrowser } from "@/lib/theia-browser/engine";
import { DEPTH_CLOSE } from "@/lib/theia-browser/config";
import {
  closenessOrGuess,
  fanGeometry,
  mapPoint,
  offsetOf,
  urgencyColour,
} from "@/lib/theia-browser/topdown";
import type { Scene } from "@/lib/theia-browser/scene";
import type { DepthPicture } from "@/lib/theia-browser/vision.worker";

// The in-browser demo: Theia's eyes, voice and ears run on the visitor's own
// device. The logic lives in src/lib/theia-browser/.
export const Route = createFileRoute("/demo")({
  head: () => ({
    meta: [
      { title: "Theia — Try it on your device" },
      {
        name: "description",
        content:
          "Try Theia with your own camera: she spots what's around you, warns you when something's close, and answers when you hold the talk button. Runs entirely in your browser.",
      },
      { property: "og:title", content: "Theia — Try it on your device" },
      {
        property: "og:description",
        content: "Try Theia live with your own camera and microphone, right in your browser.",
      },
    ],
  }),
  component: Demo,
});

const PARTS: { part: Part; name: string; what: string }[] = [
  { part: "eyes", name: "Eyes", what: "spotting 160 kinds of things, and how near they are" },
  { part: "voice", name: "Voice", what: "Theia's own voice" },
  { part: "ears", name: "Ears", what: "understanding you when you hold the talk button" },
];

const EMPTY: PartProgress = { loaded: 0, total: 0, ready: false };

function Demo() {
  const [status, setStatus] = useState<DemoStatus>("idle");
  const [message, setMessage] = useState(
    "Press Start. Your browser will ask for your camera and microphone.",
  );
  const [voice, setVoice] = useState<VoiceEngine>("piper");
  const [progress, setProgress] = useState<Record<Part, PartProgress>>({
    eyes: EMPTY,
    voice: EMPTY,
    ears: EMPTY,
  });
  const [captions, setCaptions] = useState<string[]>([]);
  const [heard, setHeard] = useState("");
  const [earsReady, setEarsReady] = useState(false);
  const [talking, setTalking] = useState(false);
  const [showDepth, setShowDepth] = useState(false);
  const [speed, setSpeed] = useState("");
  const [mirror, setMirror] = useState(false);
  const video = useRef<HTMLVideoElement | null>(null);
  const overlay = useRef<HTMLCanvasElement | null>(null);
  const topView = useRef<HTMLCanvasElement | null>(null);
  const engine = useRef<TheiaBrowser | null>(null);
  const lastDepth = useRef<DepthPicture | null>(null);
  const showDepthRef = useRef(showDepth);
  showDepthRef.current = showDepth;

  useEffect(() => () => engine.current?.stop(), []);

  async function start() {
    setCaptions([]);
    setHeard("");
    if (!engine.current) {
      // Loaded on demand: the AI libraries only download when someone presses Start.
      const { TheiaBrowser } = await import("@/lib/theia-browser/engine");
      engine.current = new TheiaBrowser({
        onStatus: (next, text) => {
          setStatus(next);
          setMessage(text);
          if (next !== "live") setTalking(false);
        },
        onProgress: (part, p) => setProgress((all) => ({ ...all, [part]: p })),
        onCaption: (text) => setCaptions((all) => [text, ...all].slice(0, 8)),
        onHeard: (text) => setHeard(text || "(nothing I could make out)"),
        onEarsReady: setEarsReady,
        onScene: (scene, depth, info) => {
          if (depth) lastDepth.current = depth;
          setMirror(info.mirror);
          draw(
            overlay.current,
            video.current,
            scene,
            showDepthRef.current ? lastDepth.current : null,
          );
          drawTopView(topView.current, scene);
          setSpeed(
            `${info.backend === "webgpu" ? "WebGPU" : "WebAssembly"} · ${Math.round(info.ms)} ms a frame`,
          );
        },
      });
    }
    if (video.current) void engine.current.start(video.current, voice);
  }

  function stop() {
    engine.current?.stop();
    setStatus("idle");
    setTalking(false);
    setMessage("Theia is stopped.");
    draw(overlay.current, video.current, { objects: [], updatedAt: 0 }, null);
    drawTopView(topView.current, { objects: [], updatedAt: 0 });
  }

  function talkDown() {
    if (status !== "live" || talking) return;
    setTalking(true);
    engine.current?.startTalking();
  }

  function talkUp() {
    if (!talking) return;
    setTalking(false);
    engine.current?.stopTalking();
  }

  const running = status === "loading" || status === "live";

  return (
    <div className="live-page">
      <header className="site-header">
        <div className="page-width header-inner">
          <Link to="/" className="wordmark" aria-label="Theia, back to the home page">
            <Eye className="brand-symbol" strokeWidth={1.3} aria-hidden="true" />
            Theia<span aria-hidden="true">.</span>
          </Link>
          <Link to="/" className="live-back">
            <ArrowLeft aria-hidden="true" /> Back to the story
          </Link>
        </div>
      </header>

      <section className="section live-section" aria-labelledby="demo-title">
        <div className="page-width live-layout">
          <div>
            <span className="eyebrow">Live demo · runs on your device</span>
            <h1 id="demo-title" className="live-title">
              Try Theia.
            </h1>
            <p className="section-intro">
              Point your camera around. Theia tells you what she notices, where it is, and warns you
              when something is close or coming towards you. Hold the talk button to ask her what's
              ahead, where the door is, or who's around.
            </p>

            <div
              className={`live-status live-status-${status === "loading" ? "connecting" : status}`}
              role="status"
              aria-live="polite"
            >
              <Radio aria-hidden="true" /> <span>{message}</span>
            </div>

            {status !== "idle" && (
              <ul className="demo-parts" aria-label="Loading Theia">
                {PARTS.map(({ part, name, what }) => {
                  const p = progress[part];
                  const percent = p.ready
                    ? 100
                    : p.total
                      ? Math.round((p.loaded / p.total) * 100)
                      : 0;
                  return (
                    <li key={part}>
                      <div className="demo-part-head">
                        <strong>{name}</strong>
                        <span>
                          {p.failed ? (
                            "couldn't load"
                          ) : p.ready ? (
                            <>
                              <Check aria-hidden="true" /> ready
                            </>
                          ) : p.total ? (
                            `${(p.loaded / 1e6).toFixed(0)} of ${(p.total / 1e6).toFixed(0)} MB`
                          ) : (
                            "waiting…"
                          )}
                        </span>
                      </div>
                      <Progress value={percent} aria-label={`${name}: ${percent}%`} />
                      <span className="demo-part-what">{what}</span>
                    </li>
                  );
                })}
              </ul>
            )}

            {!running && (
              <div className="live-form">
                <Button size="lg" className="live-start" onClick={() => void start()}>
                  <Power aria-hidden="true" /> Start Theia
                </Button>
                <label className="demo-toggle">
                  <Switch
                    checked={voice === "kokoro"}
                    onCheckedChange={(on) => setVoice(on ? "kokoro" : "piper")}
                  />
                  Most natural voice (slower: a few seconds per sentence; for powerful computers)
                </label>
                <p className="quiet-note">
                  Everything runs inside your browser: nothing is recorded, saved or sent anywhere.
                  The first visit downloads about 150 to 200 MB of models (best on Wi-Fi); after
                  that Theia starts in seconds. On a phone, the back camera is used. Works best in
                  Chrome or Edge.
                </p>
              </div>
            )}

            {running && (
              <div className="live-controls">
                <button
                  type="button"
                  className={`live-talk ${talking ? "is-talking" : ""}`}
                  aria-pressed={talking}
                  aria-describedby="demo-talk-help"
                  disabled={status !== "live" || !earsReady}
                  onPointerDown={(e) => {
                    e.currentTarget.setPointerCapture(e.pointerId);
                    talkDown();
                  }}
                  onPointerUp={talkUp}
                  onPointerCancel={talkUp}
                  onKeyDown={(e) => {
                    if ((e.key === " " || e.key === "Enter") && !e.repeat) {
                      e.preventDefault();
                      talkDown();
                    }
                  }}
                  onKeyUp={(e) => {
                    if (e.key === " " || e.key === "Enter") {
                      e.preventDefault();
                      talkUp();
                    }
                  }}
                  onContextMenu={(e) => e.preventDefault()}
                >
                  <Mic aria-hidden="true" />
                  {talking
                    ? "Listening… release when done"
                    : earsReady
                      ? "Hold to talk"
                      : "Getting my ears ready…"}
                </button>
                <p id="demo-talk-help" className="quiet-note">
                  Press and hold this button (or hold Space or Enter on it) while you speak, then
                  let go. Try “What’s around me?”, “Is the way clear?”, “Where is the door?” or
                  “What is that person wearing?”
                </p>
                <label className="demo-toggle">
                  <Switch checked={showDepth} onCheckedChange={setShowDepth} />
                  Show how near things are (depth view)
                </label>
                <Button variant="outline" onClick={stop}>
                  <Power aria-hidden="true" /> Stop Theia
                </Button>
              </div>
            )}

            <p className="quiet-note demo-alt">
              Theia is a student project and can miss things: never rely on it instead of a cane, a
              guide dog or a person. Want the full version that runs on the project laptop?{" "}
              <Link to="/live">Connect to it here</Link>.
            </p>
          </div>

          <div className="live-view">
            <div className="demo-stage">
              <video
                ref={video}
                className={`demo-video ${mirror ? "is-mirrored" : ""}`}
                muted
                playsInline
                aria-label="Your camera, as Theia sees it"
              />
              <canvas ref={overlay} className="demo-overlay" aria-hidden="true" />
              {speed && <span className="demo-speed">{speed}</span>}
            </div>
            <div className="demo-topview">
              <canvas ref={topView} aria-hidden="true" />
            </div>
            <p className="demo-legend" aria-hidden="true">
              <span className="legend-green">Green</span> seen ·{" "}
              <span className="legend-orange">Orange</span> close ·{" "}
              <span className="legend-red">Red</span> coming closer. The top view shows you as the
              white dot; it is relative, not to scale.
            </p>
            <div className="live-captions">
              <h2 className="live-captions-title">What Theia said</h2>
              {heard && <p className="live-heard">You said: “{heard}”</p>}
              {captions.length === 0 ? (
                <p className="quiet-note">Nothing yet.</p>
              ) : (
                <ol className="live-caption-list">
                  {captions.map((text, i) => (
                    <li key={`${i}-${text}`}>{text}</li>
                  ))}
                </ol>
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

// ---------------- Drawing what Theia sees ----------------

/** Size a canvas to its on-screen box (sharp on high-density screens) and return its context. */
function prepare(canvas: HTMLCanvasElement) {
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  return { ctx, width, height };
}

/** Boxes, names and nearness over the camera picture; optionally the depth map. */
function draw(
  canvas: HTMLCanvasElement | null,
  video: HTMLVideoElement | null,
  scene: Scene,
  depth: DepthPicture | null,
) {
  if (!canvas || !video) return;
  const ready = prepare(canvas);
  if (!ready) return;
  const { ctx, width, height } = ready;

  if (depth) {
    // Near = warm and bright, far = dark and cool.
    const picture = new ImageData(depth.width, depth.height);
    for (let i = 0; i < depth.closeness.length; i++) {
      const v = depth.closeness[i]! / 255;
      picture.data[i * 4] = Math.round(255 * Math.min(1, v * 1.6));
      picture.data[i * 4 + 1] = Math.round(200 * v * v);
      picture.data[i * 4 + 2] = Math.round(160 * (1 - v));
      picture.data[i * 4 + 3] = 150;
    }
    const small = document.createElement("canvas");
    small.width = depth.width;
    small.height = depth.height;
    small.getContext("2d")?.putImageData(picture, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(small, 0, 0, width, height);
  }

  ctx.font = "600 14px system-ui, sans-serif";
  ctx.textBaseline = "top";
  for (const o of scene.objects) {
    const [x1, y1, x2, y2] = [
      o.box[0] * width,
      o.box[1] * height,
      o.box[2] * width,
      o.box[3] * height,
    ];
    const colour = urgencyColour(o);
    ctx.lineWidth = o.nearness === "close" ? 3 : 2;
    ctx.strokeStyle = colour;
    ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    // A five-step nearness meter from the depth model (relative, not a distance).
    const steps = o.closeness === null ? 0 : Math.max(1, Math.round(o.closeness * 5));
    const meter = o.closeness === null ? "" : ` ${"▮".repeat(steps)}${"▯".repeat(5 - steps)}`;
    const text = `${o.label} · ${o.approaching ? "coming closer" : o.nearness === "close" ? "close" : "farther"}${meter}`;
    const tw = ctx.measureText(text).width + 10;
    const ty = y1 > 22 ? y1 - 22 : y1;
    ctx.fillStyle = colour;
    ctx.fillRect(x1, ty, tw, 22);
    ctx.fillStyle = "#111";
    ctx.fillText(text, x1 + 5, ty + 4);
  }
}

/** The laptop's "Top view" panel: the user at the bottom, objects placed by side and nearness. */
function drawTopView(canvas: HTMLCanvasElement | null, scene: Scene) {
  if (!canvas) return;
  const ready = prepare(canvas);
  if (!ready) return;
  const { ctx, width, height } = ready;
  const { user, side, forward, halfFov } = fanGeometry(width, height);

  ctx.fillStyle = "#1c1c1c";
  ctx.fillRect(0, 0, width, height);

  // The fan: edges of the camera view, and the left / ahead / right split.
  ctx.strokeStyle = "#5a5a5a";
  ctx.lineWidth = 1;
  for (const offset of [-1, -1 / 3, 1 / 3, 1]) {
    const end = mapPoint(offset, 0, width, height);
    ctx.beginPath();
    ctx.moveTo(user.x, user.y);
    ctx.lineTo(end.x, end.y);
    ctx.stroke();
  }
  // The ring where depth starts to count as "close".
  const close = 0.1 + (1 - DEPTH_CLOSE) * 0.9;
  ctx.beginPath();
  ctx.ellipse(
    user.x,
    user.y,
    close * side,
    close * forward,
    0,
    -Math.PI / 2 - halfFov,
    -Math.PI / 2 + halfFov,
  );
  ctx.stroke();
  ctx.fillStyle = "#fff";
  ctx.beginPath();
  ctx.arc(user.x, user.y, 7, 0, Math.PI * 2);
  ctx.fill();

  ctx.textBaseline = "alphabetic";
  ctx.font = "600 14px system-ui, sans-serif";
  ctx.fillText("Top view", 10, 22);
  ctx.font = "11px system-ui, sans-serif";
  ctx.fillStyle = "#8a8a8a";
  ctx.fillText("relative, not to scale", 10, 38);

  // Far objects first, so near ones are drawn on top.
  ctx.font = "600 12px system-ui, sans-serif";
  const objects = [...scene.objects].sort((a, b) => closenessOrGuess(a) - closenessOrGuess(b));
  for (const o of objects) {
    const p = mapPoint(offsetOf(o), closenessOrGuess(o), width, height);
    const colour = urgencyColour(o);
    ctx.fillStyle = colour;
    ctx.beginPath();
    ctx.arc(p.x, p.y, 8, 0, Math.PI * 2);
    ctx.fill();
    // Keep the name inside the panel near the right edge.
    const tw = ctx.measureText(o.label).width;
    const tx = p.x + 11 + tw > width - 4 ? p.x - 11 - tw : p.x + 11;
    ctx.fillText(o.label, tx, p.y + 4);
  }
}
