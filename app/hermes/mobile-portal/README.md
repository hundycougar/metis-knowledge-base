# Mobile portal (Hermes & Metis, Android Fold)

Source of truth for the portal served by the `hermes-mobile` user unit from
`~/apps/mobile-portal/` (FastAPI on 127.0.0.1:9120, published on the tailnet only by
`tailscale serve` at `https://personal-assistant-vps.tail8bf3d1.ts.net:9121`; requests must
carry the owner's Tailscale identity, see `TailnetOwnerGuard` in `server.py`).

Deploy after editing here:

    rsync -a --exclude __pycache__ hermes/mobile-portal/ ~/apps/mobile-portal/
    systemctl --user restart hermes-mobile
