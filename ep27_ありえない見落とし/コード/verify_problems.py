# -*- coding: utf-8 -*-
"""㉗：試験画像の一覧（problems.json）を作って、決めておいた一覧と同じかを確かめる。
Hugging Face から tier_manifest.csv（約0.7MB）を取る。画像はここでは取らない。"""
import json, os, sys
import common as cm


def main():
    os.makedirs(cm.CACHE, exist_ok=True)
    if not (os.path.exists(cm.MANIFEST) and os.path.getsize(cm.MANIFEST) > 100000):
        import requests
        url = cm.HF + "/raw/main/tier_manifest.csv"
        print("一覧を取りにいく：", url, flush=True)
        r = requests.get(url, timeout=120)
        if r.status_code != 200:
            print("★一覧を取れなかった：HTTP %s" % r.status_code)
            sys.exit(1)
        with open(cm.MANIFEST, "wb") as f:
            f.write(r.content)
    text = open(cm.MANIFEST, encoding="utf-8").read()
    sel = cm.select(text)
    sha = cm.selection_sha1(sel)
    per = {}
    for s in sel:
        per[s["tier"]] = per.get(s["tier"], 0) + 1
    for t in cm.TIERS:
        print("  %s %s：%d 枚" % (cm.TIER_JA[t], t, per.get(t, 0)))
    print("  合計 %d 枚／SHA-1 %s" % (len(sel), sha))
    if len(sel) != cm.EXPECT_N or sha != cm.EXPECT_SHA1:
        print("★決めておいた一覧と違う（期待 %d 枚／%s）。公開データが変わった可能性。" % (cm.EXPECT_N, cm.EXPECT_SHA1))
        sys.exit(1)
    bad = [s for s in sel if s["anchor"] not in cm.COCO_SET or any(p not in cm.COCO_SET for p in s["partners"])]
    if bad:
        print("★80種類の名前に無い物がある：", bad[:3])
        sys.exit(1)
    with open(cm.PROBLEMS, "w", encoding="utf-8") as f:
        json.dump(sel, f, ensure_ascii=False, indent=0)
    print("全問一致（problems.json を書いた）")


if __name__ == "__main__":
    main()
