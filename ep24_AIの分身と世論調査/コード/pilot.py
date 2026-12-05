# -*- coding: utf-8 -*-
"""下見（同期呼び出し）：12人（各区分1人）×（A 1回＋B 1回＋C 2回）× 3モデル ＝ 144回

  python pilot.py --mock   APIを使わない動作確認（mock_log.jsonl）
  python pilot.py          本物のAPI（pilot_log.jsonl）

確かめること：モデルIDが通るか／答えが番号1文字で返るか／見込みが決まった形で返るか／
実際のトークン量（本番の費用の見積もり直し）。1回ごとに1行出す
"""
import argparse, os, random, sys, time
import common as cm

PILOT_REPS = 2


def mock_call(provider, job):
    job_id, pid, kind, rep = job
    rng = random.Random(f"{provider}|{job_id}")
    if rng.random() < 0.03:
        return "", "max_tokens", "mock", 600, 2000
    if kind == "B":
        v = [rng.randint(0, 60) for _ in range(5)]
        return '{"1": %d, "2": %d, "3": %d, "4": %d, "0": %d}' % tuple(v), "end_turn", "mock", 400, 40
    a = str(rng.choice([1, 2, 2, 3, 3, 4, 0]))
    return rng.choice(["{a}", "「{a}」", "**{a}**", "{a}（選択肢）"]).format(a=a), "end_turn", "mock", 600, 3


def run(provider, job, log, mock):
    for attempt in range(1, 5):
        try:
            parsed = mock_call(provider, job) if mock else cm.call_sync(provider, job[2], cm.user_message(job[1], job[2]))
            return cm.record(log, provider, job, parsed, "mock" if mock else "sync")
        except Exception as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            cm.log_error(log, provider, job[0], e, "sync")
            if code in (400, 401, 403, 404):
                print(f"NG  {provider} {job[0]}  {str(e)[:300]}", flush=True)
                return None
            time.sleep(5 * attempt)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    log = os.path.join(cm.HERE, "mock_log.jsonl" if a.mock else "pilot_log.jsonl")
    if os.path.exists(log):
        os.remove(log)
    jobs = cm.jobs(cm.PILOT_IDS, PILOT_REPS)
    main_jobs = cm.jobs()
    n_kind = {k: sum(1 for j in main_jobs if j[2] == k) for k in "ABC"}
    print(f"下見：{len(cm.PILOT_IDS)}人 ×（A 1回＋B 1回＋C {PILOT_REPS}回）× {len(cm.PROVIDERS)}モデル ＝ {len(jobs) * len(cm.PROVIDERS)} 回", flush=True)
    fail, total_yen = 0, 0.0
    for prov in cm.PROVIDERS:
        print(f"[{prov}] {cm.MODELS[prov]}", flush=True)
        recs = []
        for i, job in enumerate(jobs, 1):
            r = run(prov, job, log, a.mock)
            recs.append((job, r))
            show = "NG" if r is None else (r.get("answer") if job[2] != "B" else ("見込み" if r["result"] == "ok" else "読めない"))
            print(f"  [{i}/{len(jobs)}] {job[0]} {cm.PERSON[job[1]]['区分']} → {show}", flush=True)
            if i == 1 and r is None:
                print("  最初の1回が通らないため、このモデルは打ち切り", flush=True)
                recs += [(j, None) for j in jobs[1:]]
                break
        good = [r for _j, r in recs if r]
        fail += len(recs) - len(good)
        if not good:
            continue
        served = sorted({str(r["model_served"]) for r in good})
        yen = 0.0
        pin, pout = cm.PRICE[prov]
        for k in "ABC":
            g = [r for r in good if r["kind"] == k]
            if not g:
                continue
            tin = sum(r["in_tokens"] or 0 for r in g) / len(g)
            tout = sum(r["out_tokens"] or 0 for r in g) / len(g)
            yen += (tin * pin + tout * pout) / 1e6 * n_kind[k] * 0.5 * cm.YEN_PER_DOLLAR
        total_yen += yen
        for k in "ABC":
            g = [r for r in good if r["kind"] == k]
            if not g:
                continue
            tin = sum(r["in_tokens"] or 0 for r in g) / len(g)
            tout = sum(r["out_tokens"] or 0 for r in g) / len(g)
            tmax = max(r["out_tokens"] or 0 for r in g)
            unp = sum(1 for r in g if r["result"] != "ok")
            if k == "B":
                inner = f"読めない {unp}"
            else:
                d = {}
                for r in g:
                    d[r["answer"] or "読めない"] = d.get(r["answer"] or "読めない", 0) + 1
                inner = f"答えの内訳 {dict(sorted(d.items()))}"
            stops = sorted({str(r["stop"]) for r in g})
            print(f"  {k}：成功 {len(g)}  入力 {tin:.0f}・出力 {tout:.1f}（最大 {tmax}）トークン  {inner}  止まり方 {stops}", flush=True)
        print(f"  応答したモデル：{', '.join(served)}", flush=True)
        print(f"  → 本番 {len(main_jobs)} 回で 約{yen:.0f}円（バッチ半額）", flush=True)
    print(f"本番の見積もり 合計 約{total_yen:.0f}円（バッチ半額・1ドル{cm.YEN_PER_DOLLAR}円）", flush=True)
    print(f"失敗 {fail}。", flush=True)
    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
