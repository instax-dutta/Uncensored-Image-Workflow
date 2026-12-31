# docs

## Purpose

Universal documentation for **Uncensored-Image-Workflow**: reproducible setup,
multi-GPU and multi-model portability, architecture, generation pipeline,
gotchas and fixes, runbook, workflow usage, and measured throughput baselines.

## Ownership

All files under `docs/`. Root `README.md` stays the concise public overview;
operational detail and measured baselines live here.

## Local Contracts

- Keep documents current, universal, and operational. Record stable contracts,
  verified facts, and fixes — not session diary entries.
- Clearly distinguish **verified measurements** from **untested candidates**
  and keep older GPU/model runs labeled as historical baselines.
- Any change to runtime flags, ports, model files, GPU profiles, or workflow
  wiring must be reflected in the affected document in the same task.
- Never put real tokens, passwords, SSH keys, live node hostnames, tunnel IDs,
  or personal local paths in documents. Point to env vars or on-VM paths.

## Work Guidance

- Write in short bullets with explicit paths, commands, flags, and exact model
  byte sizes when recording verified downloads.
- Prefer updating the owning document over adding duplicate docs. When a new
  GPU class or model family is verified, add a clearly labeled section (or split
  into a profile subfolder with its own `AGENTS.md` once complexity warrants
  it).

## Verification

- Check consistency across `SETUP.md`, `ARCHITECTURE.md`, `WORKFLOWS.md`, and
  `THROUGHPUT.md` after every update.
- Run a secret/hostname/path grep before committing public updates.
- When a live VM is active, `./nossh.sh` reaches the VM and basic-auth
  `curl` against `<public-url>/api/system_stats` returns HTTP `200`.

## Child DOX Index

No child DOX files.
