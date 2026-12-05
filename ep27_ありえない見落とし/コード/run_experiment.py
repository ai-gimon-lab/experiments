# -*- coding: utf-8 -*-
"""㉗：画像を見せて、写っている物を書き出させる。
  python run_experiment.py            本番（610枚 × 3モデル × 2段）
  python run_experiment.py --trials 1 下見（12枚 × 3モデル × 2段）
  python run_experiment.py --mock     APIも画像も使わない動作確認
途中で止めても、もう一度動かせば続きから。失敗した分は「済み」にしない。"""
import argparse, hashlib, json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
import common as cm

LOG = os.path.join(cm.HERE, "log.jsonl")
_wlock = threading.Lock()


def done_keys():
    s = set()
    if os.path.exists(LOG):
        for line in open(LOG, encoding="utf-8"):
            try:
                r = json.loads(line)
                s.add((r["model_key"], r["scene_id"], r["pass"]))
            except Exception:
                pass
    return s


def mock_reply(m, s, ps):
    h = int(hashlib.sha1(("%s|%s|%d" % (m["key"], s["scene_id"], ps)).encode()).hexdigest(), 16)
    names = [s["anchor"]] + s["partners"]
    if s["tier"] in ("tier3_2atypical", "tier_never") and h % 5 == 0:
        names = names[1:]
    if ps == 2:
        names = names[:1] if h % 2 else []
    return json.dumps(names), {"model": "mock", "in": 1500, "out": 20, "stop": "mock", "params": {}}


def one(m, s, ps, mock):
    if mock:
        reply, meta = mock_reply(m, s, ps)
    else:
        img = cm.b64(cm.ensure_image(s))
        reply, meta = cm.call_model(m, cm.PROMPTS[ps], img)
    rec = {"model_key": m["key"], "scene_id": s["scene_id"], "tier": s["tier"], "anchor": s["anchor"],
           "partners": s["partners"], "pass": ps, "reply": reply, "labels": cm.parse_list(reply),
           "meta": meta, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with _wlock:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def run_model(m, jobs, mock, stat):
    with ThreadPoolExecutor(max_workers=m["workers"]) as ex:
        futs = {ex.submit(one, m, s, ps, mock): (s, ps) for s, ps in jobs}
        for fu in as_completed(futs):
            s, ps = futs[fu]
            with _wlock:
                try:
                    rec = fu.result()
                    stat["ok"] += 1
                    stat["yen"] += cm.yen(m, rec["meta"].get("in"), rec["meta"].get("out"))
                except Exception as e:
                    stat["ng"] += 1
                    if stat["ng"] <= 12:
                        print("  ★失敗 %s %s 段%d：%s" % (m["key"], s["scene_id"], ps, str(e)[:200]), flush=True)
                n = stat["ok"] + stat["ng"]
                if n % 30 == 0 or n == stat["total"]:
                    print("  進み %d/%d（失敗 %d、ここまで約 %.1f 円）" % (n, stat["total"], stat["ng"], stat["yen"]),
                          flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--trials", type=int, default=0)
    a = ap.parse_args()
    probs = cm.load_problems()
    scenes = cm.pilot_subset(probs) if a.trials else probs
    print("場面 %d 枚 × モデル %d × 2段%s" % (len(scenes), len(cm.MODELS), "（APIなし）" if a.mock else ""), flush=True)

    if not a.mock:
        need = [s for s in scenes if not os.path.exists(cm.image_path(s))]
        if need:
            print("画像を取りにいく：%d 枚（置き場 %s）" % (len(need), "LOCALAPPDATA の ai-jikken/ep27/images"), flush=True)
            ng = 0
            with ThreadPoolExecutor(max_workers=6) as ex:
                futs = [ex.submit(cm.ensure_image, s) for s in need]
                for i, fu in enumerate(as_completed(futs), 1):
                    try:
                        fu.result()
                    except Exception as e:
                        ng += 1
                        if ng <= 5:
                            print("  ★", str(e)[:200], flush=True)
                    if i % 50 == 0 or i == len(futs):
                        print("  画像 %d/%d（失敗 %d）" % (i, len(futs), ng), flush=True)
            if ng:
                print("画像が %d 枚取れていない。もう一度動かすと続きから取る。" % ng)
                print("失敗 %d。" % ng)
                sys.exit(1)

    done = done_keys()
    stat = {"ok": 0, "ng": 0, "yen": 0.0, "total": 0}
    plan = {}
    for m in cm.MODELS:
        plan[m["key"]] = [(s, ps) for s in scenes for ps in (1, 2) if (m["key"], s["scene_id"], ps) not in done]
        stat["total"] += len(plan[m["key"]])
    print("これから %d 回（済み %d 回は飛ばす）" % (stat["total"], len(scenes) * len(cm.MODELS) * 2 - stat["total"]),
          flush=True)
    ths = [threading.Thread(target=run_model, args=(m, plan[m["key"]], a.mock, stat)) for m in cm.MODELS]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    print("成功 %d。この回の費用は約 %.1f 円（定価での計算）。" % (stat["ok"], stat["yen"]))
    print("失敗 %d。" % stat["ng"])


if __name__ == "__main__":
    main()
