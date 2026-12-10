<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.

## What Lovable manages

Rules outside this block are the project's own. Change the pieces below in
Lovable, not by hand. With the [Lovable MCP](https://mcp.lovable.dev)
connected, `send_message` asks Lovable to do it; otherwise ask the user to
use the editor.

- **Database.** Do not add or edit `supabase/migrations/` or `drizzle/`.
  Ask Lovable to change the schema.
- **Generated files.** Do not edit a file whose header says it is automatically
  generated.
- **AI gateway.** Keep model calls on Lovable's gateway, and keep
  `LOVABLE_API_KEY` out of browser code.
- **Connectors.** Lovable provides native connectors. `list_connectors` shows
  which are enabled; `add_connector` only returns the dashboard link. When a
  connector is enabled, calls go through the connector gateway and need
  `LOVABLE_API_KEY`. When Lovable does not provide one, users can bring their
  own key and store it in Secrets.
- **Secrets.** Lovable manages them. Do not put secret values in the repo.
<!-- LOVABLE:END -->

- Keep the informational website at the index route with in-page section anchors because this project explicitly requests one scrolling page.
- Keep scripted demo data in a browser-safe module and render its playback in a Radix dialog; this separates the simulated experience from real camera or detection capabilities.
- Use global semantic design tokens for website styling; bundle the hero illustration locally and retain its generated asset pointer as provenance so it renders on independent hosting.

## device/ folder

The device/ folder is a separate Python project. Never modify, move or delete anything inside device/.

## Live demo (/live)

`src/routes/live.tsx`, `src/lib/theia-live.ts` and `public/theia-offline.wav` connect the site to Theia's server on the project laptop. Visual restyling of the page is fine, but keep this logic intact:

- Do not change the WebSocket messages, the access-code field, the "frame_done" handshake (one frame at a time, old frames dropped), or the 16 kHz microphone format; they must match `device/server/app.py`.
- Play only the audio the server sends. Never use `speechSynthesis` or the Web Speech API.
- Keep "stop" interrupting playback (hazard warnings come next) and keep the offline clip playing when the connection drops, so silence is never mistaken for a clear path.
- Keep the Start button, the hold-to-talk button and their keyboard and screen-reader support (`aria-pressed`, `role="status"`).
- Never store the access code; never record or save camera frames or audio.

## In-browser demo (/demo)

`src/routes/demo.tsx` and `src/lib/theia-browser/` run Theia entirely in the visitor's browser (no server, no access code). The home page's "Try Theia live" buttons go here; /live stays for the laptop server. Visual restyling is fine, but keep this logic intact:

- Wording comes from `persona.ts`, a port of `device/persona/persona.py`. Warnings and greetings play from clips in `public/voice/` (made by `tools/web-demo/make_assets.py`); a test checks every warning has a clip, so change the Python wording and rerun the script, never only one side.
- Speak only with Theia's own voices, Piper or Kokoro (clips in `public/voice/piper/` and `public/voice/kokoro/`, or `voice.worker.ts`). Never use `speechSynthesis` or the Web Speech API.
- Warnings interrupt other speech; descriptions that waited too long are dropped; the user holding the talk button silences everything except warnings.
- Never state a distance in metres or promise the way is safe; describe people by clothing only.
- Keep the Start button, the hold-to-talk button and their keyboard and screen-reader support (`aria-pressed`, `role="status"`).
- Never record, store or upload camera frames or audio.
- `public/models/theia-yoloe.onnx` must stay under 25 MB (the host's per-file limit); `make_assets.py` stores its weights as 16-bit for that reason.
