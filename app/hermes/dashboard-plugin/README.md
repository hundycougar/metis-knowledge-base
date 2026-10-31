# Hermes dashboard plugin (Metis pane)

Vendored snapshot of the installed plugin at
`~/.hermes/plugins/personal-assistant/` on the Hermes VPS (source of truth
for runtime; this copy is for versioning + review).

Resync after editing the installed copy (`editor-src/` exists only in the repo):
    rsync -a --delete --exclude editor-src/ ~/.hermes/plugins/personal-assistant/ hermes/dashboard-plugin/personal-assistant/

## Note editor (`dashboard/dist/editor.js`)

Generated: a TipTap (ProseMirror) bundle built from `dashboard/editor-src/editor.src.js`.
Edit the source, then:

    cd personal-assistant/dashboard/editor-src && npm ci && npm run build
    cd ../dist && node test-editor.js && node test-editor-component.js

Markdown stays the storage format (`content_markdown`); `test-editor.js` pins the round trip.
Deploy by copying `dist/editor.js` to `~/.hermes/plugins/personal-assistant/dashboard/dist/`.

See skill `metis-assistant` and ADR-010: MCP + this plugin are the sole agent
surfaces (PWA retired).
