#!/usr/bin/env python3
"""Set item metadata for an existing Internet Archive item.

Reads a JSON object of metadata fields, submits a JSON Patch through the
Internet Archive Metadata Write API using IA_ACCESS_KEY / IA_SECRET_KEY, and
optionally waits until the public metadata reflects every field.
"""
import argparse
import json
import os
import time

import requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item", required=True, help="Internet Archive item identifier")
    parser.add_argument("--metadata-file", required=True, help="JSON file mapping field names to values")
    parser.add_argument("--wait-seconds", type=int, default=0, help="poll until metadata is visible")
    args = parser.parse_args()

    with open(args.metadata_file, encoding="utf-8") as handle:
        metadata = json.load(handle)
    if not isinstance(metadata, dict) or not metadata:
        raise SystemExit("metadata file must contain a non-empty JSON object")
    if "identifier" in metadata:
        raise SystemExit("refusing to patch the item identifier")

    access_key = os.environ.get("IA_ACCESS_KEY")
    secret_key = os.environ.get("IA_SECRET_KEY")
    if not access_key or not secret_key:
        raise SystemExit("IA_ACCESS_KEY and IA_SECRET_KEY must be set in the environment")

    read_url = f"https://archive.org/metadata/{args.item}"
    current = requests.get(read_url, timeout=60)
    current.raise_for_status()
    if not current.json().get("metadata"):
        raise SystemExit(f"item {args.item} does not exist")

    patch = [
        {
            "op": "add",
            "path": "/" + key.replace("~", "~0").replace("/", "~1"),
            "value": value,
        }
        for key, value in metadata.items()
    ]
    write = requests.post(
        read_url,
        data={"-target": "metadata", "-patch": json.dumps(patch)},
        headers={
            "Authorization": f"LOW {access_key}:{secret_key}",
            "User-Agent": "znertia-ia-metadata/1.1",
        },
        timeout=90,
    )
    print(f"HTTP {write.status_code}: {write.text[:500]}")
    write.raise_for_status()
    result = write.json()
    if not result.get("success"):
        raise SystemExit(f"Metadata update failed: {result.get('error', result)}")
    print(f"Metadata update queued (task_id={result.get('task_id')})")

    if args.wait_seconds <= 0:
        return
    deadline = time.time() + args.wait_seconds
    while time.time() < deadline:
        time.sleep(3)
        resp = requests.get(read_url, timeout=60)
        resp.raise_for_status()
        live = resp.json().get("metadata", {})
        if all(live.get(key) == value for key, value in metadata.items()):
            print(f"Metadata verified for {args.item}")
            return
    raise SystemExit(f"metadata did not become visible within {args.wait_seconds}s")


if __name__ == "__main__":
    main()
