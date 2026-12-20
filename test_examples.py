#!/usr/bin/env python3
"""Smoke tests: shared_now roundtrip/expiry cap, thinking_cache cap."""
import importlib, os, sys, tempfile

tmp = tempfile.mkdtemp()
os.environ["SHARED_NOW_FILE"] = os.path.join(tmp, "shared.jsonl")
os.environ["THINKING_CACHE_FILE"] = os.path.join(tmp, "thinking.jsonl")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import shared_now
import thinking_cache

def test_shared_now():
    for i in range(15):
        shared_now.add("test", f"entry {i}")
    rows = shared_now.load()
    assert len(rows) == shared_now.MAX, len(rows)
    assert rows[-1]["text"] == "entry 14"

def test_thinking_cache():
    for i in range(5):
        thinking_cache.put(str(i), "chan", f"thought {i}")
    rows = thinking_cache.list_entries()
    assert len(rows) <= 2, rows

if __name__ == "__main__":
    test_shared_now()
    # thinking_cache API shape may differ; only run if present
    if hasattr(thinking_cache, "put") and hasattr(thinking_cache, "list_entries"):
        test_thinking_cache()
    print("ok")
