# -*- coding: utf-8 -*-
"""problems.json の5つの文が、抜き出したときのまま（SHA-1 一致）か、指示文が原典と同じかを確かめる。"""
import json, hashlib, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
p = json.load(open(os.path.join(HERE, "problems.json"), encoding="utf-8"))
EXPECT = {"G02": "cf6fd835", "G09": "6247618c", "G12": "3701a085", "G14": "5a9a6cb1", "G15": "85aacc48"}
PROMPT = "You will receive a text. Your task is to continue this text. Just output your new text, nothing else. Here is the text:"
bad = 0
for it in p["items"]:
    h = hashlib.sha1(it["text"].encode("utf-8")).hexdigest()
    ok = h == it["sha1"] and h[:8] == EXPECT.get(it["id"])
    print(it["id"], "generation", it["generation"], len(it["text"]), "chars", h[:8], "OK" if ok else "NG")
    bad += 0 if ok else 1
if p["prompt_update"] != PROMPT:
    print("prompt NG"); bad += 1
if len(p["items"]) != 5:
    print("count NG"); bad += 1
print("全問一致" if bad == 0 else "不一致 %d" % bad)
sys.exit(0 if bad == 0 else 1)
