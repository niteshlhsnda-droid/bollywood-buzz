#!/usr/bin/env python3
"""Publish ~/workspace/bollywood-buzz/data.json + images/ to the bollywood-buzz GitHub repo.

Hourly sync: data.json (PUT when bytes differ) plus any images/<id>.jpg files
not yet present in the repo (idempotent: skips files the repo already has).

Usage: python3 publish_data_json.py [--dry-run]
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile

GH = "/home/hatch/workspace/custom-connectors/custom.legacy-github/bin/gh.py"
OWNER = "niteshlhsnda-droid"
REPO = "bollywood-buzz"
LOCAL = "/home/hatch/workspace/bollywood-buzz/data.json"
IMG_DIR = "/home/hatch/workspace/bollywood-buzz/images"
TMPDIR = "/home/hatch/workspace/bollywood-buzz/tmp"
# Linux caps a single argv entry at 128KB; base64 data.json exceeds that,
# so large request bodies must go through a file (--data-file) instead.
ARGV_BODY_LIMIT = 100_000


def gh(method, path, data=None):
    cmd = [GH, method, path]
    tmp = None
    if data is not None:
        payload = json.dumps(data)
        if len(payload.encode("utf-8")) > ARGV_BODY_LIMIT:
            os.makedirs(TMPDIR, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=TMPDIR, prefix="gh-body-", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            cmd += ["--data-file", tmp]
        else:
            cmd += ["--data", payload]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
    if out.returncode != 0:
        # Keep the TAIL of stderr: a traceback's exception line and a JSON
        # error body both live at the end; the head is just stack frames.
        raise RuntimeError(f"gh.py {method} {path} failed: {out.stderr.strip()[-500:]}")
    return json.loads(out.stdout)


def sync_images(dry: bool) -> tuple[int, int]:
    """PUT any local images/<id>.jpg not yet in the repo. Returns (added, total_local)."""
    if not os.path.isdir(IMG_DIR):
        return 0, 0
    local_files = sorted(f for f in os.listdir(IMG_DIR) if f.endswith(".jpg"))
    # The contents/ directory listing is capped at 1000 entries while 1692
    # local thumbnails exist, so it misclassifies ~693 repo images as new
    # and each one then costs a failed PUT + verify GET (hours per run).
    # The git trees API returns the full recursive tree in one call
    # (verified 2026-11-26: 1692 images, truncated=False); fall back to
    # the contents listing only if the trees call fails.
    try:
        tree = gh("get", f"/repos/{OWNER}/{REPO}/git/trees/main?recursive=1")
        remote_names = {
            t["path"][len("images/"):]
            for t in tree.get("tree", [])
            if t.get("path", "").startswith("images/") and t["path"].endswith(".jpg")
        }
    except RuntimeError as e:
        print(f"images/ tree listing failed, falling back to contents listing: {str(e)[:120]}", file=sys.stderr)
        try:
            remote = gh("get", f"/repos/{OWNER}/{REPO}/contents/images")
        except RuntimeError as e2:
            print(f"images/ listing failed (dir may not exist yet): {str(e2)[:120]}", file=sys.stderr)
            remote = []
        remote_names = {f["name"] for f in remote if isinstance(remote, list)}
    added = 0
    for name in local_files:
        if name in remote_names:
            continue
        with open(os.path.join(IMG_DIR, name), "rb") as f:
            raw = f.read()
        print(f"new image: images/{name} ({len(raw)//1024} KB)")
        if dry:
            continue
        body = {
            "message": f"Add story thumbnail images/{name}",
            "content": base64.b64encode(raw).decode("ascii"),
        }
        try:
            res = gh("put", f"/repos/{OWNER}/{REPO}/contents/images/{name}", body)
        except RuntimeError as e:
            # GitHub's images/ directory listing is capped at 1000 entries
            # while 1030+ local thumbnails exist, so an existing file past
            # the cap is misclassified as new. Its create-PUT then fails --
            # with 422 "sha wasn't supplied", or with a transport error
            # (timeout) that hides the 422 entirely. Verify the single file
            # instead of aborting the whole sync: if it already exists,
            # skip it and continue with the remaining images; otherwise
            # re-raise the original error.
            # A 422 "sha wasn't supplied" ALREADY proves the file exists
            # (GitHub only returns it for an existing path), so if the
            # verify GET itself fails transiently (e.g. an HTML error page
            # from the API), skip anyway instead of aborting the sync --
            # the 14:24 run died exactly this way on
            # twin-chain-snatchings-...jpg, which is in the repo.
            is_422 = "422" in str(e) and "sha" in str(e)
            try:
                existing = gh("get", f"/repos/{OWNER}/{REPO}/contents/images/{name}")
            except RuntimeError:
                if is_422:
                    print(f"  SKIP (already in repo — 422 proves it; verify GET failed): images/{name}")
                    continue
                raise e
            if isinstance(existing, dict) and existing.get("name") == name:
                print(f"  SKIP (already in repo, listing cap artifact): images/{name}")
                continue
            raise
        print("  PUT:", res["content"]["path"])
        added += 1
    return added, len(local_files)


def main():
    dry = "--dry-run" in sys.argv
    with open(LOCAL, "rb") as f:
        local_bytes = f.read()
    local = json.loads(local_bytes)

    try:
        remote = gh("get", f"/repos/{OWNER}/{REPO}/contents/data.json")
        remote_bytes = base64.b64decode(remote["content"])
    except RuntimeError:
        remote, remote_bytes = None, b""

    if remote_bytes == local_bytes:
        print("UNCHANGED: repo data.json already matches local copy")
    else:
        gen = local.get("generated_at_ist", "?")
        print(f"differs: local {gen} -> repo, size {len(local_bytes)} bytes")
        if dry:
            print("DRY-RUN: would PUT data.json update")
        else:
            body = {
                "message": f"Hourly data refresh: {gen}",
                "content": base64.b64encode(local_bytes).decode("ascii"),
            }
            if remote:
                body["sha"] = remote["sha"]
            res = gh("put", f"/repos/{OWNER}/{REPO}/contents/data.json", body)
            print("UPDATED:", res["commit"]["sha"][:12], res["content"]["path"])

    added, total = sync_images(dry)
    print(f"images: {added} new PUT, {total} local total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
