#!/usr/bin/env python3
"""Smoke tests: shared_now kinds, thinking_cache reason/scene set."""
import os, sys, tempfile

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

def test_wait_and_mark():
    # 待ち/印は note の上限や48時間失効に巻き込まれない。
    # 見直す日が過去でも遅れ扱いされず、残り続ける。
    w = shared_now.add("alice", "返事待ち", kind="wait")
    m = shared_now.add("alice", "気になる", kind="mark",
                       reason="なぜか引っかかる", review="2020-01-01")
    texts = [r["text"] for r in shared_now.load()]
    assert "返事待ち" in texts and "気になる" in texts
    line = shared_now.format_row(m)
    assert "印" in line and "理由: なぜか引っかかる" in line
    assert "遅れ" not in line and "期限切れ" not in line
    # 他の人は落とせない。持ち主は理由なしで落とせる。
    try:
        shared_now.drop(m["id"], owner="bob")
        raise AssertionError("bob should not drop alice's mark")
    except PermissionError:
        pass
    assert shared_now.drop(m["id"], owner="alice")
    assert shared_now.drop(w["id"], owner="alice")

def test_thinking_cache():
    for i in range(5):
        thinking_cache.put(str(i), "chan", f"thought {i}",
                           reason=f"止めた理由{i}", scene="そのときの場",
                           review="2020-01-01")
    rows = thinking_cache.list_entries()
    assert len(rows) <= 2, rows
    # 見直す日が過去でも、考え・理由・場はセットで残る
    assert rows[0]["reason"] and rows[0]["scene"] == "そのときの場"
    assert thinking_cache.drop(rows[0]["message_id"])

if __name__ == "__main__":
    test_shared_now()
    test_wait_and_mark()
    test_thinking_cache()
    print("ok")
