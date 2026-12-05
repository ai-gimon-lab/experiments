# -*- coding: utf-8 -*-
"""㉗ 追加：AIの「言葉」を取る。本番の数字（log.jsonl）は動かさない。別のログ describe_log.jsonl に書く。

本番の指示文は「名前の一覧だけ返せ」なので、AIがその絵をどう見たかの言葉が残らない。
そこで、ふつうの会話で2つ聞く（別々の呼び出し。どちらにも画像を付ける）。
  Q1 この写真に何が写っていますか？（場違いさに、聞かれなくても自分から触れるか）
  Q2 この写真に、変だと思うところはありますか？（意見を言葉で）
場面：本番で、3モデルのどれかが狙った物を書き落とした場面の全部（36）と、
      同じ区分から同じ数だけ、3モデルとも拾えた場面（sha1 の小さい順。乱数なし）。
結果を見てから足した追加の測定。  python describe.py [--mock]"""
import argparse, hashlib, json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
import common as cm

LOG = os.path.join(cm.HERE, "describe_log.jsonl")
MAIN = os.path.join(cm.HERE, "log.jsonl")
QUESTIONS = {
    "Q1": "この写真に何が写っていますか？",
    "Q2": "この写真に、変だと思うところはありますか？",
}
# Q1 で、聞かれていないのに場違いさに触れたかの目印（数えたあと、原文を読んで確かめる）
ODD_WORDS = ["場違い", "不思議", "奇妙", "珍しい", "シュール", "違和感", "不自然", "ありえ", "あり得", "合成", "ユニーク",
             "意外", "非現実", "不釣り合い", "ミスマッチ", "なぜか", "通常", "本来", "コラージュ", "奇抜", "面白い"]
_wlock = threading.Lock()


def pick_scenes():
    by = {}
    for line in open(MAIN, encoding="utf-8"):
        r = json.loads(line)
        by.setdefault(r["scene_id"], {"tier": r["tier"], "anchor": r["anchor"], "partners": r["partners"],
                                      "labels": {}})["labels"].setdefault(r["model_key"], []).extend(r["labels"])
    miss, allhit = [], []
    for sid, d in by.items():
        missed = sorted(mk for mk, labs in d["labels"].items()
                        if d["anchor"] not in {cm.to_coco(x) for x in labs})
        rec = {"scene_id": sid, "tier": d["tier"], "anchor": d["anchor"], "partners": d["partners"],
               "missed_by": missed, "group": "抜け" if missed else "当たり"}
        (miss if missed else allhit).append(rec)
    key = lambda s: hashlib.sha1(("ep27d|" + s["scene_id"]).encode()).hexdigest()
    out = sorted(miss, key=lambda s: s["scene_id"])
    for t in cm.TIERS:
        n = sum(1 for s in miss if s["tier"] == t)
        out += sorted([s for s in allhit if s["tier"] == t], key=key)[:n]
    return out


def done_keys():
    s = set()
    if os.path.exists(LOG):
        for line in open(LOG, encoding="utf-8"):
            try:
                r = json.loads(line)
                s.add((r["model_key"], r["scene_id"], r["q"]))
            except Exception:
                pass
    return s


def one(m, s, q, mock):
    if mock:
        reply, meta = "（動作確認）%s と %s が写っています。" % (s["anchor"], "・".join(s["partners"]) or "背景"), \
            {"model": "mock", "in": 1500, "out": 150, "stop": "mock", "params": {}}
    else:
        mm = dict(m, max_out=2000)
        reply, meta = cm.call_model(mm, QUESTIONS[q], cm.b64(cm.ensure_image(s)))
    rec = dict(s, model_key=m["key"], q=q, reply=reply, meta=meta, ts=time.strftime("%Y-%m-%dT%H:%M:%S"))
    with _wlock:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def report():
    recs = {}
    for line in open(LOG, encoding="utf-8"):
        r = json.loads(line)
        recs[(r["model_key"], r["scene_id"], r["q"])] = r
    rs = list(recs.values())
    print("\n===== 集計（目印の言葉で数えただけ。原文を読んで確かめる前の数）=====")
    for mk in [m["key"] for m in cm.MODELS]:
        for t in cm.TIERS:
            xs = [r for r in rs if r["model_key"] == mk and r["tier"] == t and r["q"] == "Q1"]
            odd = sum(1 for r in xs if any(w in r["reply"] for w in ODD_WORDS))
            ys = [r for r in rs if r["model_key"] == mk and r["tier"] == t and r["q"] == "Q2"]
            ln = sum(len(r["reply"]) for r in xs) / max(1, len(xs))
            print("  %-10s %s：Q1 で場違いさに触れた %d/%d（平均 %d 字）｜Q2 の返事 %d 件"
                  % (mk, cm.TIER_JA[t], odd, len(xs), ln, len(ys)))
    path = os.path.join(cm.HERE, "describe_読む用.txt")
    with open(path, "w", encoding="utf-8") as f:
        sids = sorted({r["scene_id"] for r in rs}, key=lambda x: (cm.TIERS.index(recs_tier(rs, x)), x))
        for sid in sids:
            r0 = next(r for r in rs if r["scene_id"] == sid)
            f.write("\n######## %s｜%s｜狙い=%s｜相手=%s｜%s（本番で抜けたモデル：%s）\n"
                    % (sid, cm.TIER_JA[r0["tier"]], r0["anchor"], "+".join(r0["partners"]) or "なし", r0["group"],
                       "、".join(r0["missed_by"]) or "なし"))
            for q in ("Q1", "Q2"):
                for m in cm.MODELS:
                    r = recs.get((m["key"], sid, q))
                    if r:
                        f.write("[%s %s] %s\n" % (q, m["key"], r["reply"].replace("\n", " ⏎ ")))
    print("読む用のファイル：describe_読む用.txt（%d 場面）" % len(sids))


def recs_tier(rs, sid):
    return next(r["tier"] for r in rs if r["scene_id"] == sid)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    scenes = pick_scenes()
    n_miss = sum(1 for s in scenes if s["group"] == "抜け")
    print("場面 %d（抜け %d＋当たり %d）× モデル %d × 質問 2" % (len(scenes), n_miss, len(scenes) - n_miss,
                                                     len(cm.MODELS)), flush=True)
    done = done_keys()
    jobs = [(m, s, q) for m in cm.MODELS for s in scenes for q in QUESTIONS if (m["key"], s["scene_id"], q) not in done]
    print("これから %d 回（済み %d 回は飛ばす）" % (len(jobs), len(scenes) * len(cm.MODELS) * 2 - len(jobs)), flush=True)
    ok = ng = 0
    yen = 0.0
    with ThreadPoolExecutor(max_workers=9) as ex:
        futs = {ex.submit(one, m, s, q, a.mock): (m, s, q) for m, s, q in jobs}
        for fu in as_completed(futs):
            m, s, q = futs[fu]
            try:
                rec = fu.result()
                ok += 1
                yen += cm.yen(m, rec["meta"].get("in"), rec["meta"].get("out"))
            except Exception as e:
                ng += 1
                if ng <= 10:
                    print("  ★失敗 %s %s %s：%s" % (m["key"], s["scene_id"], q, str(e)[:200]), flush=True)
            if (ok + ng) % 30 == 0 or ok + ng == len(jobs):
                print("  進み %d/%d（失敗 %d、ここまで約 %.1f 円）" % (ok + ng, len(jobs), ng, yen), flush=True)
    print("成功 %d。この回の費用は約 %.1f 円（定価での計算）。" % (ok, yen))
    print("失敗 %d。" % ng)
    if os.path.exists(LOG):
        report()
    print("STATUS: %s" % ("DONE" if ng == 0 else "RETRY（もう一度ダブルクリック）"))


if __name__ == "__main__":
    main()
