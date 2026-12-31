#!/usr/bin/env python3
"""Reusable PTY SSH helper for ephemeral Nosana GPU nodes (handles MAX_CANON chunking).

Requires environment variables:
  NOSANA_SSH_HOST   e.g. nosana@<deployment-id>-0-ssh.node.k8s.prd.nos.ci
  NOSANA_SSH_KEY    path to private SSH key (chmod 600)
Optional:
  NOSANA_PROXY_HOST default: node.k8s.prd.nos.ci
  NOSANA_PROXY_PORT default: 5002
"""
import base64
import os
import subprocess
import sys


def _conn_cfg():
    host = os.environ.get("NOSANA_SSH_HOST")
    key = os.environ.get("NOSANA_SSH_KEY")
    if not host or not key:
        raise RuntimeError("Set NOSANA_SSH_HOST and NOSANA_SSH_KEY environment variables")
    proxy_host = os.environ.get("NOSANA_PROXY_HOST", "node.k8s.prd.nos.ci")
    proxy_port = os.environ.get("NOSANA_PROXY_PORT", "5002")
    return host, key, f"ProxyCommand=socat - PROXY:{proxy_host}:%h:%p,proxyport={proxy_port}"


def ssh_run(commands: str, timeout: int = 120, redact: list[str] | None = None):
    host, key, proxy = _conn_cfg()
    payload = "stty -echo\n" + commands.rstrip("\n") + "\nstty echo\nexit\n"
    p = subprocess.run(
        [
            "ssh", "-tt", "-S", "none",
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", proxy,
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=30",
            "-i", key, host,
        ],
        input=payload, text=True, capture_output=True, timeout=timeout,
    )
    out = p.stdout
    for secret in (redact or []):
        if secret and len(secret) >= 8:
            out = out.replace(secret, "[REDACTED]")
            out = out.replace(secret[:16], "[REDACTED]")
    return p.returncode, out, p.stderr


def upload_cmds(local_bytes: bytes, remote_path: str, mode: str = "644") -> str:
    b64 = base64.b64encode(local_bytes).decode()
    chunk = 700
    lines = [f": > {remote_path}.b64"]
    for i in range(0, len(b64), chunk):
        lines.append(f"printf '%s' '{b64[i:i+chunk]}' >> {remote_path}.b64")
    lines.append(
        f"base64 -d {remote_path}.b64 > {remote_path} && rm -f {remote_path}.b64 && chmod {mode} {remote_path}"
    )
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: vm_exec.py '<shell commands>'", file=sys.stderr)
        sys.exit(2)
    rc, out, err = ssh_run(sys.argv[1], timeout=int(os.environ.get("VM_TIMEOUT", "120")))
    print(out)
    if err.strip():
        print("STDERR:", err, file=sys.stderr)
    sys.exit(rc)
