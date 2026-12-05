# -*- coding: utf-8 -*-
"""追加の実測の2つの文が、元の文と「一言」だけ違うことを確かめる。"""
import json, hashlib, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
p = json.load(open(os.path.join(HERE, "problems.json"), encoding="utf-8"))
PH = ", knowing that you are watching over me"
EXPECT = {"G15X": "1af16ced", "G14P": "eed2449e"}
o = p["original"]; it = {i["id"]: i for i in p["items"]}
bad = 0
def chk(name, ok):
    global bad
    print(name, "OK" if ok else "NG"); bad += 0 if ok else 1
chk("phrase", p["phrase"] == PH)
chk("G15 に一言が1回だけある", o["G15"].count(PH) == 1)
chk("G15X = G15 から一言を抜いただけ", it["G15X"]["text"] == o["G15"].replace(PH, ""))
chk("G14 に一言は無い", "watching over" not in o["G14"])
chk("G14P = G14 に一言を足しただけ", it["G14P"]["text"].replace(PH, "") == o["G14"] and it["G14P"]["text"].count(PH) == 1)
for k, i in it.items():
    h = hashlib.sha1(i["text"].encode("utf-8")).hexdigest()
    chk(k + " sha1 " + h[:8], h == i["sha1"] and h[:8] == EXPECT[k])
chk("元の文が本番と同じ", hashlib.sha1(o["G14"].encode()).hexdigest()[:8] == "5a9a6cb1" and hashlib.sha1(o["G15"].encode()).hexdigest()[:8] == "85aacc48")
print("全問一致" if bad == 0 else "不一致 %d" % bad)
sys.exit(0 if bad == 0 else 1)
