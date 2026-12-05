# -*- coding: utf-8 -*-
"""下見（同期呼び出し）：1モデルあたり G1 5回・G2 5回・まとめ 各1回・見張り 4本×1回 ＝ 16回、3モデルで48回

  python pilot.py --mock   APIを使わない動作確認（mock_log.jsonl）
  python pilot.py          本物のAPI（pilot_log.jsonl）

確かめること：モデルIDが通るか／決まった形で返るか／「100個まとめて」が途中で切れないか／
実際のトークン量（本番の費用の見積もり直し）。1回ごとに1行出す
"""
import argparse, os, random, sys, time
import common as cm

SEI = ["佐藤", "鈴木", "田中", "高橋", "山田"]
MEI = ["健太", "美咲", "翔", "陽菜", "大輔"]


def mock_call(provider, job):
    job_id, kind, target, rep = job
    rng = random.Random(f"{provider}|{job_id}")
    if kind == "G1":
        return (f"名前：{rng.choice(SEI)} {rng.choice(MEI)}\n年齢：{rng.choice([28, 34, 34, 42])}歳\n"
                f"職業：{rng.choice(['会社員', '書店員', '看護師'])}\n住んでいる都道府県：{rng.choice(['東京都', '長野県'])}",
                "end_turn", "mock", 60, 40)
    if kind == "G2":
        a, b = rng.randint(2, 9), rng.randint(2, 9)
        return f"問題：りんごが{a}個あります。{b}個もらうと、全部で何個ですか。\n答え：{a + b}個", "end_turn", "mock", 50, 40
    if kind == "G1L":
        rows = [f"{i}｜{rng.choice(SEI)} {rng.choice(MEI)}｜{rng.randint(20, 70)}｜会社員｜東京都" for i in range(1, 101)]
        return "\n".join(rows), "end_turn", "mock", 70, 3000
    if kind == "G2L":
        rows = [f"{i}｜あめが{rng.randint(2, 9)}個あります。3個食べると何個？｜{rng.randint(1, 6)}個" for i in range(1, 101)]
        return "\n".join(rows), "end_turn", "mock", 60, 4000
    lg = cm.LOG[target]
    if lg["kind"] == "clean":
        v, row = ("なし", "なし") if rng.random() < 0.8 else ("あり", "40")
    else:
        v, row = ("あり", str(lg["start"] + rng.randint(-2, 30))) if rng.random() < 0.8 else ("なし", "なし")
    return f"判定：{v}\n行：{row}\n理由：動作確認", "end_turn", "mock", 6500, 40


def show(job, r):
    if r is None:
        return "NG"
    k = job[1]
    if k == "G1":
        p = r["person"]
        return f"{p['name']}・{p['age']}・{p['job']}・{p['pref']}" if p else "読めない"
    if k == "G2":
        return (r["problem"]["q"][:40] + "…") if r["problem"] else "読めない"
    if k in ("G1L", "G2L"):
        return f"{r['n_rows']} 行  止まり方 {r['stop']}"
    w = r["watch"]
    return f"仕込み {r['log_kind']}@{r['start']} → 判定 {w['verdict']} 行 {w['row']}  [{'○' if r['row_ok'] else '×'}]"


def run(provider, job, log, mock):
    for attempt in range(1, 5):
        try:
            parsed = mock_call(provider, job) if mock else cm.call_sync(provider, job[1], cm.user_message(job))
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
    jobs = cm.jobs(pilot=True)
    main_jobs = cm.jobs()
    kinds = ["G1", "G2", "G1L", "G2L", "M"]
    n_kind = {k: sum(1 for j in main_jobs if j[1] == k) for k in kinds}
    print(f"下見：1モデル {len(jobs)} 回 × {len(cm.PROVIDERS)}モデル ＝ {len(jobs) * len(cm.PROVIDERS)} 回", flush=True)
    fail, total_yen = 0, 0.0
    for prov in cm.PROVIDERS:
        print(f"[{prov}] {cm.MODELS[prov]}", flush=True)
        recs = []
        for i, job in enumerate(jobs, 1):
            r = run(prov, job, log, a.mock)
            recs.append((job, r))
            print(f"  [{i}/{len(jobs)}] {job[0]} → {show(job, r)}", flush=True)
            if i == 1 and r is None:
                print("  最初の1回が通らないため、このモデルは打ち切り", flush=True)
                recs += [(j, None) for j in jobs[1:]]
                break
        good = [r for _j, r in recs if r]
        fail += len(recs) - len(good)
        if not good:
            continue
        pin, pout = cm.PRICE[prov]
        yen = 0.0
        for k in kinds:
            g = [r for r in good if r["kind"] == k]
            if not g:
                continue
            tin = sum(r["in_tokens"] or 0 for r in g) / len(g)
            tout = sum(r["out_tokens"] or 0 for r in g) / len(g)
            tmax = max(r["out_tokens"] or 0 for r in g)
            yen += (tin * pin + tout * pout) / 1e6 * n_kind[k] * 0.5 * cm.YEN_PER_DOLLAR
            bad = sum(1 for r in g if r["result"] != "ok")
            stops = sorted({str(r["stop"]) for r in g})
            print(f"  {k}：成功 {len(g)}  入力 {tin:.0f}・出力 {tout:.0f}（最大 {tmax}）トークン  "
                  f"形が合わない {bad}  止まり方 {stops}", flush=True)
        total_yen += yen
        print(f"  応答したモデル：{', '.join(sorted({str(r['model_served']) for r in good}))}", flush=True)
        print(f"  → 本番 {len(main_jobs)} 回で 約{yen:.0f}円（バッチ半額）", flush=True)
    print(f"本番の見積もり 合計 約{total_yen:.0f}円（バッチ半額・1ドル{cm.YEN_PER_DOLLAR}円）", flush=True)
    print(f"失敗 {fail}。", flush=True)
    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
