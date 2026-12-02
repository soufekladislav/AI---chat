> **0.4.1:** Starý přepínač UI již neplatí. Pouze nový frontend; před nasazením spustit `upgrade-0.4.1.sql`, rollback návratem k předchozímu vydání (aditivní tabulka zůstane). Následující text zachovává historický postup 0.4 preview.

# Fresh Chat – první Assistant UI preview (0.4)
Opt-in test, not a production release. The existing Flask app and MariaDB schema are retained. The official ChatGPT example's primitives drive the thread, composer, scrolling and copy actions. CSS/labels are adapted for Fresh. The conversation list uses the existing API. No cloud runtime or provider credentials in browser. Existing API is synchronous; no simulated streaming. Only controls with working backend support are presented.

## Build and preview
Node 22:
```sh
cd frontend
npm install --no-audit --no-fund
npm run build
cd ..
```
The build outputs static/fresh-chat-ui/entry.js, style.css and hashed chunks. CI builds and tests the source, uploads the deployment overlay and on a successful main build commits only the verified static frontend and package-lock.json into main. PR runs cannot write to main. Do not deploy until the publication job succeeds and static/fresh-chat-ui/entry.js and style.css are present in main. Do not copy node_modules to EXON.
On a backed-up staging copy, overlay app.py, chat_store.py, templates/assistant.html and static/fresh-chat-ui/ (all files); preserve .env, .htaccess, database, old templates/static assets and Passenger configuration. No SQL migration. Restart Passenger. Sign in and open /?ui=assistant. If build files are absent, legacy remains active. /?ui=legacy always selects legacy; default is legacy unless FRESH_CHAT_UI=assistant in server .env. Set only after successful acceptance. No version bump of existing production backend until actual release.
Rollback: FRESH_CHAT_UI=legacy and restart; legacy files unchanged. Never deploy from a branch to live without testing.

## Acceptance checklist
Desktop and mobile 360px: sidebar open/close, new chat, select history, send, Markdown/table/code, copy, long scroll and jump to end, reload, delete confirmation, error 502/429 and no auto retry, two accounts and auth/CSRF. Test real Engine response and check existing chat history and PWA. Existing history is limited to 80 conversations/300 messages; title filter only covers loaded entries. No attachment, dictation, edit, retry, cancel or feedback button yet: server contracts still required (issues #4, #6–#9, #12). Existing persona/profile/memory links remain; PWA registration/manifest remain, install banner and historical persona metadata rendering still need parity testing. Browser build and live deployment not claimed until verified.
