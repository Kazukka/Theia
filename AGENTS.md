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
