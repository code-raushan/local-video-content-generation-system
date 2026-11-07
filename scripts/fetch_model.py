#!/usr/bin/env python3
"""Fetch a Hugging Face repo with parallel range downloads (aria2c).

Single-stream HF downloads are throttled on many networks; 16 connections are not.
Usage: python scripts/fetch_model.py <repo> <local_dir>
"""
from __future__ import annotations

import hashlib
import fnmatch
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path


def hf_token() -> str | None:
    """Read a Hugging Face token from env or the standard CLI token file.

    Gated repos (e.g. LTX-2.5 derivatives) return 401 without this. The token is
    only sent to huggingface.co; the hf-mirror fallback is kept for ungated repos.
    """
    for name in ("HF_TOKEN", "HUGGINGFACE_HUB_TOKEN"):
        value = os.environ.get(name)
        if value:
            return value.strip()
    for path in (
        Path.home() / ".cache" / "huggingface" / "token",
        Path.home() / ".huggingface" / "token",
    ):
        if path.exists():
            value = path.read_text().strip()
            if value:
                return value
    return None


def sha256(path: Path, chunk: int = 1 << 22) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(chunk):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    repo = sys.argv[1]
    local = Path(sys.argv[2])
    local.mkdir(parents=True, exist_ok=True)

    token = hf_token()
    api = f"https://huggingface.co/api/models/{repo}?blobs=true"
    request = urllib.request.Request(
        api, headers={"Authorization": f"Bearer {token}"} if token else {}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        data = json.load(response)
    if data.get("gated") and not token:
        print(
            f"{repo} is gated. Run `hf auth login`, accept the model terms, "
            "or export HF_TOKEN before downloading.",
            file=sys.stderr,
        )
        return 2

    files = data.get("siblings", [])
    includes = sys.argv[3:]
    if includes:
        files = [
            f for f in files
            if any(fnmatch.fnmatch(f["rfilename"], pattern) for pattern in includes)
        ]
    total = sum((f.get("size") or 0) for f in files)
    print(f"{repo}: {len(files)} files · {total / 1e9:.2f} GB → {local}", flush=True)

    marker_path = local / ".verified.json"
    verified = json.loads(marker_path.read_text()) if marker_path.exists() else {}
    done = 0
    for index, item in enumerate(files, 1):
        name = item["rfilename"]
        size = item.get("size") or 0
        expected = (item.get("lfs") or {}).get("sha256")
        dest = local / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and size and abs(dest.stat().st_size - size) < 1024:
            if expected and verified.get(name) == expected:
                done += size
                continue
            # A complete file with no aria2 control file can be verified in place.
            control = Path(str(dest) + ".aria2")
            if expected and not control.exists():
                print(f"[{index}/{len(files)}] verifying {name}", flush=True)
                if sha256(dest) == expected:
                    verified[name] = expected
                    marker_path.write_text(json.dumps(verified, indent=2, sort_keys=True))
                    done += size
                    continue
        quoted = urllib.parse.quote(name)
        url = f"https://huggingface.co/{repo}/resolve/main/{quoted}"
        mirror = f"https://hf-mirror.com/{repo}/resolve/main/{quoted}"
        print(f"[{index}/{len(files)}] {name} ({size / 1e6:.1f} MB)", flush=True)
        cmd = [
            "aria2c", "-x", "16", "-s", "16", "-k", "1M",
            "--file-allocation=none", "--console-log-level=warn",
            "--auto-file-renaming=false", "--allow-overwrite=true",
            "--retry-wait=5", "--max-tries=0",
            "--timeout=60", "--connect-timeout=30",
            "--lowest-speed-limit=0",
            "-d", str(dest.parent), "-o", dest.name,
        ]
        if token:
            # Never send the token to the third-party mirror.
            cmd.append(f"--header=Authorization: Bearer {token}")
            cmd.append(url)
        else:
            cmd.extend([url, mirror])
        result = subprocess.run(cmd)
        if result.returncode != 0:
            print(f"FAILED: {name}", file=sys.stderr)
            return result.returncode

        if expected:
            actual = sha256(dest)
            if actual != expected:
                print(f"    checksum mismatch, restarting {name}", flush=True)
                dest.unlink(missing_ok=True)
                Path(str(dest) + ".aria2").unlink(missing_ok=True)
                result = subprocess.run(cmd)
                if result.returncode != 0:
                    print(f"FAILED: {name}", file=sys.stderr)
                    return result.returncode
                actual = sha256(dest)
            if actual != expected:
                print(f"FAILED: checksum still wrong for {name}", file=sys.stderr)
                return 3
            verified[name] = expected
            marker_path.write_text(json.dumps(verified, indent=2, sort_keys=True))
            print("    sha256 verified", flush=True)

        done += size
        print(f"    total {done / 1e9:.2f} GB / {total / 1e9:.2f} GB", flush=True)
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
