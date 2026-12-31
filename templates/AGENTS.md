# templates

## Purpose

Sanitized deployment configuration templates copied onto target GPU nodes so
services come up consistently without hand-editing shell-escaped configs.

## Ownership

All config templates under `templates/`:

- `comfy.nginx.conf` - HTTP basic-auth + WebSocket reverse-proxy config
  (`:8189` -> `127.0.0.1:8188`, `client_max_body_size 50m`, `600s` timeouts).

## Local Contracts

- Keep nginx variables (`$http_upgrade`, `$connection_upgrade`, `$host`)
  verbatim. Never shell-escape them to `\$http_upgrade` or WebSocket upgrades
  fail with HTTP 400.
- Proxy only to loopback (`127.0.0.1:8188`); ComfyUI must not bind `0.0.0.0`
  without authentication in front.
- Never commit `.htpasswd`, real passwords, TLS private keys, or live tunnel
  identities/hostnames.

## Work Guidance

- Copy templates onto target VMs directly instead of rewriting inline through
  double-quoted shell heredocs.
- Add new reusable service templates here (e.g., supervisor scripts, new proxy
  configs) as additional GPU/model setups are standardized.

## Verification

- On a target VM with nginx installed: `nginx -t` passes and WebSocket upgrade
  against `http://127.0.0.1:8189/ws?clientId=t` returns HTTP `101`.

## Child DOX Index

No child DOX files.
