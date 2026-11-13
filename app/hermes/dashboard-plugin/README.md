# Hermes dashboard plugin (Metis pane)

Source of truth for the Hermes dashboard plugin and for the standalone Metis UI.
The UI container bind-mounts this `dashboard/` directory read-only at `/plugin`
and sets `METIS_PLUGIN_BACKEND=inprocess`, so writes call `harness_ops.run` in
the UI image's Python. The Hermes dashboard on the host can still use the
`docker` backend (the default when that variable is unset).

This directory is the copy to deploy. Copy it onto the UI mount
(`/home/box/metis/metis-ui-test-fix/plugin`) and, if the Hermes dashboard is
still started on the host, onto `~/.hermes/plugins/personal-assistant/`.
Leave `*.pre-*` backups in place. `editor-src/` exists only in the repo.

## Note editor (`dashboard/dist/editor.js`)

Generated: a TipTap (ProseMirror) bundle built from `dashboard/editor-src/editor.src.js`.
Edit the source, then:

    cd personal-assistant/dashboard/editor-src && npm ci && npm run build
    cd ../dist && node test-editor.js && node test-editor-component.js

Markdown stays the storage format (`content_markdown`); `test-editor.js` pins the round trip.
Deploy by copying `dist/editor.js` to `~/.hermes/plugins/personal-assistant/dashboard/dist/`.

See skill `metis-assistant` and ADR-010: MCP + this plugin are the sole agent
surfaces (PWA retired).
