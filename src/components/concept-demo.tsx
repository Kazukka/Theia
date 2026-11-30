import { useEffect, useState } from "react";
import { Pause, Play, RotateCcw, Volume2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { RoomScene } from "@/components/room-scene";
import { DEMO_INTERVAL_MS, demoSteps, INITIAL_VOICE_ENABLED, nextDemoStep } from "@/lib/theia-demo";

export function ConceptDemo({ open, onOpenChange, onCloseFocus }: { open: boolean; onOpenChange: (open: boolean) => void; onCloseFocus: () => void }) {
  const [playing, setPlaying] = useState(false);
  const [step, setStep] = useState(-1);
  const [voice, setVoice] = useState(INITIAL_VOICE_ENABLED);
  const [speechAvailable, setSpeechAvailable] = useState(false);
  const [finished, setFinished] = useState(false);
  const current = demoSteps[step];

  useEffect(() => {
    setSpeechAvailable("speechSynthesis" in window);
  }, []);

  useEffect(() => {
    if (!open) {
      setPlaying(false);
      setStep(-1);
      setVoice(INITIAL_VOICE_ENABLED);
      setFinished(false);
    }
  }, [open]);

  useEffect(() => {
    if (!open || !playing) return;
    const timer = window.setTimeout(() => {
      const next = nextDemoStep(step);
      if (next === null) {
        setPlaying(false);
        setFinished(true);
      } else {
        setStep(next);
      }
    }, DEMO_INTERVAL_MS);
    return () => window.clearTimeout(timer);
  }, [open, playing, step]);

  useEffect(() => {
    if (!speechAvailable) return;
    window.speechSynthesis.cancel();
    if (open && voice && playing && current) {
      const utterance = new SpeechSynthesisUtterance(current.line);
      utterance.rate = 0.92;
      utterance.lang = "en-US";
      window.speechSynthesis.speak(utterance);
    }
    return () => window.speechSynthesis.cancel();
  }, [open, voice, playing, current, speechAvailable]);

  function togglePlayback() {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (step < 0 || finished) {
      setStep(0);
      setFinished(false);
      window.__lovableEvents?.track?.("project.concept_demo_started");
    }
    setPlaying(true);
  }

  function toggleVoice(enabled: boolean) {
    setVoice(enabled);
    if (enabled) window.__lovableEvents?.track?.("project.voice_captions_enabled");
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="concept-dialog" onCloseAutoFocus={(event) => { event.preventDefault(); onCloseFocus(); }}>
        <DialogHeader>
          <span className="eyebrow">A little glimpse of the idea</span>
          <DialogTitle className="demo-title">Concept demo</DialogTitle>
          <DialogDescription>Simulated scene and scripted captions—not live detection. Only camera capture works in Theia today.</DialogDescription>
        </DialogHeader>
        <RoomScene active={current?.target} />
        <div className="demo-caption" aria-live="polite" aria-atomic="true">
          <span className="eyebrow">Theia</span>
          <p>{current ? `“${current.line}”` : "A quiet room. A few things worth knowing."}</p>
        </div>
        <div className="demo-controls">
          <Button onClick={togglePlayback}>
            {playing ? <Pause /> : finished ? <RotateCcw /> : <Play />}
            {playing ? "Pause" : finished ? "Replay demo" : step < 0 ? "Play demo" : "Resume"}
          </Button>
          <div className="voice-control"><Volume2 aria-hidden="true" /><label htmlFor="demo-voice">Voice captions</label><Switch id="demo-voice" checked={voice} onCheckedChange={toggleVoice} disabled={!speechAvailable} /></div>
        </div>
        <div className="demo-progress" aria-label={`Caption ${Math.max(step + 1, 0)} of ${demoSteps.length}`}>
          {demoSteps.map((item, i) => <span key={item.line} className={i <= step ? "progress-filled" : ""} />)}
        </div>
        <p className="demo-note">{!speechAvailable ? "Spoken captions aren’t available in this browser. Written captions are always shown." : finished ? "End of concept demo. These are planned abilities, not a safety tool." : "Optional browser voice is off initially. This demo does not use your camera."}</p>
      </DialogContent>
    </Dialog>
  );
}