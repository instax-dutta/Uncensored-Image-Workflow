# docs

## Purpose

Documentation for the hosted ComfyUI image-generation service on the Nosana RTX
3090 node: reproducible setup, portability to other GPUs, architecture, generation
pipeline, gotchas and fixes, runbook, workflow usage, and performance baseline.

## Ownership

All files under `docs/`. Root `README.md` stays the short quick-start; deep
operational detail lives here.

## Local Contracts

- Keep documents current and operational. Record stable contracts and fixes, not
  session diary entries.
- Any change to runtime flags, credentials, ports, model files, or workflow
  wiring must be reflected in the affected document in the same task.
- Never put real tokens or passwords in documents. Point to their on-VM paths.
- Distinguish verified facts from unverified mitigation attempts explicitly.

## Work Guidance

- Write in short bullets with explicit paths, commands, and flags.
- Prefer fixing the owning document over adding a new one.

## Verification

- `./nossh.sh` (copied from `nossh.sh.example`) can reach the VM.
- `curl` with basic auth against the public URL `/api/system_stats` returns 200.

## Child DOX Index

No child DOX files. Folders under `docs/` have not been created.
