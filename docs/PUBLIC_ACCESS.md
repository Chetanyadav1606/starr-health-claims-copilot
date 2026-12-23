# Putting this computer on the internet

No server or domain needed. Two free ways; the launcher `start-public.cmd` picks the best one available.

| | Tailscale Funnel | Cloudflare quick tunnel |
|---|---|---|
| Account | Free, sign in once | None |
| Address | Permanent | Changes when the tunnel restarts |
| Encryption ends | On this computer | At Cloudflare |
| Use for | The submission | Quick tests |

## Set up Tailscale Funnel once

1. Install Tailscale for Windows from https://tailscale.com/download and sign in.
2. In a terminal run `tailscale funnel 8000`. The first time it shows a link: open it and allow Funnel. Then press Ctrl+C.
3. Double-click `start-public.cmd`. After a minute the window shows `PUBLIC ADDRESS, tested: https://...ts.net`.

## Keep it running

- Leave the window open and the computer plugged in and online. The launcher keeps it awake and restarts what stops. Closing the lid can still put a laptop to sleep.
- After a restart or a Windows update, sign in and double-click `start-public.cmd` again.
- `data/public.log` shows when anything went down.

## Data

Documents, database, OCR and language model stay on this computer in India. With Tailscale, relays only pass on encrypted traffic. With Cloudflare, traffic is decrypted at Cloudflare on the way. This is for the synthetic competition data; for real claims use a server in an approved India region ([DEPLOYMENT.md](DEPLOYMENT.md)).
