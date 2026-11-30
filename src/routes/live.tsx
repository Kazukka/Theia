import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Eye, Mic, Power, Radio } from "lucide-react";
import { Button } from "@/components/ui/button";
import { TheiaLiveClient, type LiveStatus } from "@/lib/theia-live";

// The live demo: the visitor's camera and microphone, Theia's server on the
// project laptop. The connection logic lives in src/lib/theia-live.ts.
export const Route = createFileRoute("/live")({
  head: () => ({
    meta: [
      { title: "Theia — Live demo" },
      {
        name: "description",
        content:
          "Try Theia live: point your camera around and hear what Theia notices, or hold the talk button to ask it something.",
      },
      { property: "og:title", content: "Theia — Live demo" },
      {
        property: "og:description",
        content: "Try Theia live with your own camera and microphone.",
      },
    ],
  }),
  component: Live,
});

const SERVER_KEY = "theia-server"; // only the address is remembered, never the code

function Live() {
  const [server, setServer] = useState("");
  const [code, setCode] = useState("");
  const [status, setStatus] = useState<LiveStatus>("idle");
  const [message, setMessage] = useState(
    "Enter the server address and access code, then start Theia.",
  );
  const [captions, setCaptions] = useState<string[]>([]);
  const [heard, setHeard] = useState("");
  const [talking, setTalking] = useState(false);
  const video = useRef<HTMLVideoElement | null>(null);
  const client = useRef<TheiaLiveClient | null>(null);

  useEffect(() => {
    // ?server=abc.trycloudflare.com in the link fills in the address.
    const fromLink = new URLSearchParams(window.location.search).get("server");
    setServer(fromLink ?? window.localStorage.getItem(SERVER_KEY) ?? "");
    client.current = new TheiaLiveClient({
      onStatus: (next, text) => {
        setStatus(next);
        setMessage(text);
        if (next !== "live") setTalking(false);
      },
      onCaption: (text) => setCaptions((all) => [text, ...all].slice(0, 6)),
      onHeard: (text) => setHeard(text),
    });
    return () => client.current?.stop();
  }, []);

  const running = status === "connecting" || status === "live";

  function start(event: React.FormEvent) {
    event.preventDefault();
    if (!video.current || !server.trim() || !code) return;
    window.localStorage.setItem(SERVER_KEY, server.trim());
    setCaptions([]);
    setHeard("");
    void client.current?.start(server, code, video.current);
  }

  function stop() {
    client.current?.stop();
    setStatus("idle");
    setMessage("Theia is stopped.");
  }

  function talkDown() {
    if (status !== "live" || talking) return;
    setTalking(true);
    client.current?.startTalking();
  }

  function talkUp() {
    if (!talking) return;
    setTalking(false);
    client.current?.stopTalking();
  }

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

      <section className="section live-section" aria-labelledby="live-title">
        <div className="page-width live-layout">
          <div>
            <span className="eyebrow">Live demo</span>
            <h1 id="live-title" className="live-title">
              Try Theia.
            </h1>
            <p className="section-intro">
              Point your camera around and Theia will tell you what it notices, and warn you when
              something is close. Hold the talk button to ask it anything. Theia runs on the project
              laptop, so the demo works while it is switched on.
            </p>

            <div className={`live-status live-status-${status}`} role="status" aria-live="polite">
              <Radio aria-hidden="true" /> <span>{message}</span>
            </div>

            {!running && (
              <form className="live-form" onSubmit={start}>
                <label htmlFor="live-server">Server address</label>
                <input
                  id="live-server"
                  value={server}
                  onChange={(e) => setServer(e.target.value)}
                  placeholder="something.trycloudflare.com"
                  autoComplete="off"
                  spellCheck={false}
                  required
                />
                <label htmlFor="live-code">Access code</label>
                <input
                  id="live-code"
                  type="password"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  autoComplete="off"
                  required
                />
                <Button type="submit" size="lg" className="live-start">
                  <Power aria-hidden="true" /> Start Theia
                </Button>
                <p className="quiet-note">
                  Starting asks for your camera and microphone. Nothing is recorded or saved. On a
                  phone, the back camera is used.
                </p>
              </form>
            )}

            {running && (
              <div className="live-controls">
                <button
                  type="button"
                  className={`live-talk ${talking ? "is-talking" : ""}`}
                  aria-pressed={talking}
                  aria-describedby="live-talk-help"
                  disabled={status !== "live"}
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
                  {talking ? "Listening… release when done" : "Hold to talk"}
                </button>
                <p id="live-talk-help" className="quiet-note">
                  Press and hold this button (or hold Space or Enter on it) while you speak, then
                  let go.
                </p>
                <Button variant="outline" onClick={stop}>
                  <Power aria-hidden="true" /> Stop Theia
                </Button>
              </div>
            )}
          </div>

          <div className="live-view">
            <video
              ref={video}
              className="live-video"
              muted
              playsInline
              aria-label="Your camera, as Theia sees it"
            />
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
