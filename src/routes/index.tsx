import { createFileRoute, Link } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { ArrowDown, ArrowRight, AudioLines, Camera, Radio, Check, CircleCheck, DoorClosed, Eye, Footprints, Heart, MapPin, MessageCircle, Play, ScanEye, ShieldCheck, Smile, Sparkles, Users, Zap, AppWindow } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConceptDemo } from "@/components/concept-demo";
import { developmentPhases } from "@/lib/theia-demo";
import walkingArt from "@/assets/theia-walk.png";

export const Route = createFileRoute("/")({
  head: () => ({ meta: [
    { title: "Theia — An AI visual companion" },
    { name: "description", content: "Theia is an AI visual companion that helps blind and visually impaired people understand their surroundings through real-time computer vision and a friendly voice." },
    { property: "og:title", content: "Theia — An AI visual companion" },
    { property: "og:description", content: "Theia is an AI visual companion that helps blind and visually impaired people understand their surroundings through real-time computer vision and a friendly voice." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary_large_image" },
      { name: "twitter:title", content: "Theia — An AI visual companion" },
      { name: "twitter:description", content: "Theia is an AI visual companion that helps blind and visually impaired people understand their surroundings through real-time computer vision and a friendly voice." },
  ] }),
  component: Index,
});

const scenarios = [
  { icon: AppWindow, title: "Walking towards a window", description: "A little context about what’s ahead, beyond what the cane can reach.", line: "There appears to be a window ahead of you." },
  { icon: DoorClosed, title: "Coming to a closed door", description: "A simple cue before you get there, without a stream of unnecessary detail.", line: "There’s a closed door just ahead." },
  { icon: MapPin, title: "Feeling a little lost", description: "A conversation about nearby landmarks, with honesty when the view isn’t clear.", line: "I can see a chair on your left. Shall I describe more?" },
  { icon: MessageCircle, title: "Talking with someone", description: "Quiet earphone cues about visible expressions—not guesses about feelings.", line: "The person in front of you appears to be smiling." },
];
const principles = [
  { title: "Alongside the cane. Never instead of it.", text: "Theia is an extra source of context, not a replacement for a cane or mobility skills." },
  { title: "People, not identities.", text: "Theia will never identify someone by name or use face recognition to say who they are." },
  { title: "Expressions aren’t emotions.", text: "“Appears to be smiling” describes what’s visible. It does not mean “feels happy.”" },
  { title: "It’s okay to say “I’m not sure.”", text: "When the view is unclear, Theia should say so—not fill the gaps with a guess." },
];

function Brand({ footer = false }: { footer?: boolean }) {
  return <a href="#top" className={`wordmark ${footer ? "footer-brand" : ""}`} aria-label="Theia, back to top"><Eye className="brand-symbol" strokeWidth={1.3} aria-hidden="true" />Theia<span aria-hidden="true">.</span></a>;
}

function Index() {
  const [demoOpen, setDemoOpen] = useState(false);
  const demoTrigger = useRef<HTMLButtonElement | null>(null);
  function openDemo(event: React.MouseEvent<HTMLButtonElement>) {
    demoTrigger.current = event.currentTarget;
    setDemoOpen(true);
  }
  return (
    <div id="top">
      <a className="skip-link" href="#story">Skip to content</a>
      <header className="site-header"><div className="page-width header-inner">
        <Brand />
        <nav className="site-nav" aria-label="Main navigation"><a href="#story">The idea</a><a href="#how-it-works">How it works</a><a className="desktop-nav" href="#roadmap">The journey</a></nav>
        <span className="project-tag">A student project, in progress</span>
      </div></header>

      <section className="hero" aria-labelledby="hero-title">
        <img className="hero-art" src={walkingArt} alt="Watercolor illustration of a young person wearing black camera glasses and wireless earbuds, with a white cane, walking along a leafy neighborhood path." fetchPriority="high" />
        <div className="page-width hero-inner"><div className="hero-copy">
          <span className="eyebrow">A visual companion. A human idea.</span>
          <h1 id="hero-title">Theia.</h1>
          <p className="hero-promise">A little more of the world,<br />by your side.</p>
          <p className="hero-description">An AI visual companion being built for blind and visually impaired people. To notice the little things—and share them gently.</p>
          <div className="hero-actions"><Button asChild size="lg"><a href="#how-it-works">See how it works <ArrowDown aria-hidden="true" /></a></Button><Button asChild size="lg"><Link to="/demo"><Radio aria-hidden="true" /> Try Theia live</Link></Button><Button variant="outline" size="lg" onClick={openDemo}><Play aria-hidden="true" /> Concept demo</Button></div>
          <p className="hero-footnote"><Heart aria-hidden="true" /> Built with care. Still taking its first steps.</p>
        </div></div>
      </section>

      <div className="status-band"><div className="page-width status-inner"><Camera aria-hidden="true" /><strong>Where we are today: Theia sees, speaks and listens.</strong><span className="status-divider" aria-hidden="true" /><span className="status-detail">Object detection, voice warnings and conversation work. Navigation is still ahead.</span></div></div>

      <section id="story" className="section"><div className="page-width problem-layout">
        <div><span className="eyebrow">The reason behind Theia</span><h2>A cane tells you a lot.<br />But not everything.</h2><p className="section-intro">A white cane is a trusted guide. It helps you feel the ground and find obstacles. But some parts of the world are a little further out of reach.</p><p className="section-intro">Theia begins with a simple question: what if a companion could quietly share those missing details?</p></div>
        <div className="problem-list">
          {[{ icon: Users, text: "Someone standing a few steps ahead." }, { icon: Smile, text: "A smile during a conversation." }, { icon: DoorClosed, text: "A door that’s open—or closed." }, { icon: Footprints, text: "Something that’s changed nearby." }].map(({ icon: Icon, text }) => <div className="problem-row" key={text}><Icon aria-hidden="true" /><span>{text}</span></div>)}
        </div>
      </div></section>

      <section className="section meet-section" id="meet"><div className="page-width meet-layout"><div><span className="eyebrow">Meet Theia</span><h2>Not just an answer.<br />A little company.</h2><p className="section-intro">The idea is a companion that speaks up when something matters, without waiting for a question. And when you want to talk, it talks with you—not at you.</p><p className="section-intro">A useful detail. A quiet cue. A friendly voice in your earphones, leaving you in charge.</p><span className="quiet-note">This is the experience we’re working towards, not a working feature yet.</span></div><div className="quote-layout"><span className="quote-mark" aria-hidden="true">“</span><blockquote>Hey! Someone’s in front of you. They appear to be smiling.</blockquote><span className="quiet-note">An example of what Theia might say.</span></div></div></section>

      <section className="section" id="how-it-works"><div className="page-width"><div className="center-heading"><span className="eyebrow">From a glimpse to a gentle cue</span><h2>How the idea fits together.</h2><p className="section-intro center-heading">One view of the world. Two ways to help: quick alerts when needed, and conversation when you want it.</p></div>
        <div className="flow" role="img" aria-label="Planned pipeline: camera to vision models to world state. World state branches into fast safety alerts and conversational AI. Both lead to voice in your earphones.">
          <div className="flow-node"><span className="flow-icon"><Camera /></span><span className="flow-label">Camera</span></div><ArrowRight className="flow-arrow" />
          <div className="flow-node"><span className="flow-icon"><ScanEye /></span><span className="flow-label">Vision models</span></div><ArrowRight className="flow-arrow" />
          <div className="flow-node"><span className="flow-icon"><Eye /></span><span className="flow-label">World state</span></div><ArrowRight className="flow-arrow" />
          <div className="flow-paths"><div className="flow-path"><Zap />Fast safety alerts</div><div className="flow-path"><MessageCircle />Conversational AI</div></div><ArrowRight className="flow-arrow" />
          <div className="flow-node"><span className="flow-icon"><AudioLines /></span><span className="flow-label">Voice in earphones</span></div>
        </div><p className="flow-note">This pipeline is working today. Try it on the live demo page.</p>
      </div></section>

      <section className="section everyday-section" id="everyday"><div className="page-width"><span className="eyebrow">Small moments. Meaningful details.</span><h2>A companion for the everyday.</h2><p className="section-intro">A few situations that inspire the project. These are imagined examples, not current capabilities.</p><div className="scenario-list">{scenarios.map(({ icon: Icon, title, description, line }) => <article className="scenario" key={title}><div className="scenario-icon"><Icon aria-hidden="true" /></div><div><h3>{title}</h3><p>{description}</p><q>{line}</q></div></article>)}</div></div></section>

      <section className="section principles-section" id="principles"><div className="page-width principles-layout"><div><span className="eyebrow">What matters most</span><h2>Helpful. Respectful.<br />Honest.</h2><p className="section-intro">Trust isn’t an extra feature. It’s the starting point.</p><ShieldCheck size={43} strokeWidth={1.1} aria-hidden="true" /></div><div>{principles.map(({ title, text }) => <div className="principle" key={title}><Check aria-hidden="true" /><div><h3>{title}</h3><p>{text}</p></div></div>)}</div></div></section>

      <section className="section" id="roadmap"><div className="page-width"><span className="eyebrow">One thoughtful step at a time</span><h2>A small beginning. A longer journey.</h2><p className="section-intro">Theia is an early-development, third-year engineering mini project. Here’s what’s done, and what’s still to come.</p><ol className="roadmap">{developmentPhases.map((phase, i) => <li className={phase.status === "done" ? "completed" : ""} key={phase.name}><span className="roadmap-dot" aria-hidden="true" /><span className="phase-number">Phase {i + 1}</span><h3>{phase.name}</h3><span className="phase-status">{phase.status === "done" ? "✓ Done" : "Planned"}</span></li>)}</ol><p className="quiet-note">No promised dates. Just learning, testing, and building carefully.</p><div className="closing-note"><h3>Every little detail starts with an idea.</h3><p>Take a look at a short, simulated glimpse of what Theia could become.</p><div className="hero-actions"><Button asChild><Link to="/demo"><Radio aria-hidden="true" /> Try Theia live</Link></Button><Button variant="outline" onClick={openDemo}><Play aria-hidden="true" /> Explore the concept demo</Button></div></div></div></section>

      <footer className="site-footer"><div className="page-width footer-inner"><Brand footer /><div className="footer-credit"><p>Imagined &amp; made by <strong>Ankit.</strong></p><p>A third-year engineering mini project · Still growing.</p></div></div></footer>
      <ConceptDemo open={demoOpen} onOpenChange={setDemoOpen} onCloseFocus={() => demoTrigger.current?.focus()} />
    </div>
  );
}
