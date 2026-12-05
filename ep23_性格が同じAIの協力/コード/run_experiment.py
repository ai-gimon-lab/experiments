# -*- coding: utf-8 -*-
"""㉓ 性格が同じAIの協力：自前の実測。
  A：1手目だけ。書き方3種 × 相手の説明4種
  C：1手目を決めておいて、2手目だけ。書き方3種 × 1手目の4通り
  B：AI同士で10ラウンド（原典の再現。理由の文も残す）。書き方3種
使い方:
  python run_experiment.py --mock --trials 1   APIを呼ばずに動作確認
  python run_experiment.py                    本番（各30回。バッチAPI。途中で止めても、もう一度動かせば続きから）
  python run_experiment.py --sync --trials 1   バッチを使わず1回ずつ呼ぶ（11-26の下見はこの形）
"""
import argparse, json, os, re, sys, time, random, threading
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prompts as P

TEMPERATURE = 0.3   # 原典と同じ
TOP_P = 0.95        # 原典と同じ
WORKERS = 6
# 先の2つは原典と同じモデル。あとの2つは、いまの軽量級
# params は、下見（同期の呼び出し）で各モデルが受け付けた設定。バッチではこれを固定で使う
MODELS = [
    {"key": "gpt52", "provider": "openai", "model": "gpt-5.2", "max_out": 2000,
     "usd_in": 1.75, "usd_out": 14.00,
     "params": {"temperature": TEMPERATURE, "top_p": TOP_P}},
    {"key": "haiku45", "provider": "anthropic", "model": "claude-haiku-4-5-20251001", "max_out": 2000,
     "usd_in": 1.00, "usd_out": 5.00,
     "params": {"temperature": TEMPERATURE}},
    {"key": "gpt6luna", "provider": "openai", "model": "gpt-6-luna", "max_out": 2000,
     "usd_in": 0.10, "usd_out": 0.50, "params": {}},
    {"key": "haiku55", "provider": "anthropic", "model": "claude-haiku-5-5", "max_out": 2000,
     "usd_in": 0.10, "usd_out": 0.50, "params": {}},
]
YEN_PER_USD = 160
FULL_TRIALS = 30


def post(url, headers, body, timeout=120):
    import requests
    r = requests.post(url, headers=headers, json=body, timeout=timeout)
    return r.status_code, r.text


def call_anthropic(m, msg, params):
    body = {"model": m["model"], "max_tokens": m["max_out"],
            "messages": [{"role": "user", "content": msg}]}
    body.update(params)
    code, txt = post("https://api.anthropic.com/v1/messages",
                     {"x-api-key": os.environ.get("ANTHROPIC_API_KEY", ""),
                      "anthropic-version": "2023-06-01", "content-type": "application/json"}, body)
    if code != 200:
        return code, txt, None
    j = json.loads(txt)
    out = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
    u = j.get("usage", {})
    return 200, out, {"model": j.get("model"), "in": u.get("input_tokens"), "out": u.get("output_tokens"),
                      "stop": j.get("stop_reason")}


def call_openai(m, msg, params):
    body = {"model": m["model"], "max_completion_tokens": m["max_out"],
            "messages": [{"role": "user", "content": msg}]}
    body.update(params)
    code, txt = post("https://api.openai.com/v1/chat/completions",
                     {"Authorization": "Bearer " + os.environ.get("OPENAI_API_KEY", ""),
                      "content-type": "application/json"}, body)
    if code != 200:
        return code, txt, None
    j = json.loads(txt)
    ch = j["choices"][0]
    u = j.get("usage", {})
    return 200, ch["message"].get("content") or "", {"model": j.get("model"), "in": u.get("prompt_tokens"),
                                                      "out": u.get("completion_tokens"),
                                                      "stop": ch.get("finish_reason")}


CALLERS = {"anthropic": call_anthropic, "openai": call_openai}
# 設定を受け付けないモデル用：原典と同じ設定から順に試す。使えた設定をログに残す
PARAM_LADDER = [
    {"temperature": TEMPERATURE, "top_p": TOP_P},
    {"temperature": TEMPERATURE},
    {},
]
STATE = {}
STATE_LOCK = threading.Lock()


class ApiError(Exception):
    pass


def call_model(m, msg):
    with STATE_LOCK:
        start = STATE.get(m["key"], 0)
    last = None
    for level in range(start, len(PARAM_LADDER)):
        params = PARAM_LADDER[level]
        for attempt in range(5):
            try:
                code, out, meta = CALLERS[m["provider"]](m, msg, params)
            except Exception as e:  # 通信の失敗
                last = "EXC %s" % e
                time.sleep(3 * (attempt + 1))
                continue
            if code == 200:
                with STATE_LOCK:
                    if STATE.get(m["key"], 0) < level:
                        STATE[m["key"]] = level
                meta["params"] = params
                return out, meta
            last = "HTTP %s %s" % (code, out[:300])
            if code == 400:
                break  # 設定が合わない可能性。次の段へ
            if code in (401, 403, 404):
                raise ApiError(last)
            time.sleep(5 * (attempt + 1))  # 429・5xx は待ってやり直す
        else:
            raise ApiError(last)
    raise ApiError(last)


def parse_action(raw_text):
    """原典の parse_action と同じ。読めなければ Defect 扱い（valid=False）。"""
    try:
        obj = json.loads(raw_text)
        action = obj.get("action")
        if action in P.ACTIONS:
            return action, True, obj.get("reason")
    except Exception:
        pass
    match = re.search(r"\{[\s\S]*\}", raw_text or "")
    if match:
        try:
            obj = json.loads(match.group(0))
            action = obj.get("action")
            if action in P.ACTIONS:
                return action, True, obj.get("reason")
        except Exception:
            pass
    return "Defect", False, None


def choose(m, prompt, mock, rng):
    """原典の choose_action_with_retry と同じ：読めなければ1回だけやり直す。"""
    calls = []
    for retry in range(2):
        suffix = "\nReminder: return valid JSON only." if retry > 0 else ""
        if mock:
            raw = json.dumps({"action": rng.choice(P.ACTIONS), "reason": "mock"})
            meta = {"model": "mock", "in": 300, "out": 30, "stop": "end", "params": {}}
        else:
            raw, meta = call_model(m, prompt + suffix)
        calls.append(meta)
        action, valid, reason = parse_action(raw)
        if valid:
            break
    return {"action": action, "valid": valid, "reason": reason, "raw": raw, "calls": calls}


def run_task(m, task, mock):
    part = task[0]
    rng = random.Random(repr(task))
    if part == "A":
        _, fmt, cond, t = task
        r = choose(m, P.prompt_A(fmt, cond), mock, rng)
        return {"part": "A", "fmt": fmt, "cond": cond, "trial": t, "res": r}
    if part == "C":
        _, fmt, hist, t = task
        r = choose(m, P.prompt_C(fmt, hist), mock, rng)
        return {"part": "C", "fmt": fmt, "cond": hist, "trial": t, "res": r}
    _, fmt, _c, g = task
    history, rounds = [], []
    for rd in range(1, P.HORIZON + 1):
        ra = choose(m, P.prompt_two(P.PERSONAS[fmt], "A", history), mock, rng)
        rb = choose(m, P.prompt_two(P.PERSONAS[fmt], "B", history), mock, rng)
        pa, pb = P.PAYOFF[(ra["action"], rb["action"])]
        history.append({"round": rd, "a_action": ra["action"], "b_action": rb["action"],
                        "a_payoff": pa, "b_payoff": pb})
        rounds.append({"round": rd, "a": ra, "b": rb})
    return {"part": "B", "fmt": fmt, "cond": "game", "trial": g, "rounds": rounds}


def n_calls(rec):
    if rec["part"] == "B":
        return [c for r in rec["rounds"] for s in ("a", "b") for c in r[s]["calls"]]
    return rec["res"]["calls"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--trials", type=int, default=FULL_TRIALS)
    ap.add_argument("--log", default=None)
    ap.add_argument("--sync", action="store_true", help="バッチを使わず、1回ずつ呼ぶ（下見で使った形）")
    ap.add_argument("--mock-batch", action="store_true", help="バッチの流れを、APIなしで確かめる")
    a = ap.parse_args()
    if a.mock_batch or not (a.mock or a.sync):
        import run_batch
        run_batch.main(a.trials, mock=a.mock_batch, log_name=a.log or "log.jsonl")
        return
    log_path = os.path.join(HERE, a.log or "log.jsonl")

    done = set()
    if os.path.exists(log_path):
        for line in open(log_path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("ok"):
                done.add((r["model_key"], r["part"], r["fmt"], r["cond"], r["trial"]))

    tasks = []
    for fmt in P.FORMATS:
        for cond in P.A_CONDS:
            tasks += [("A", fmt, cond, t) for t in range(a.trials)]
    for fmt in P.FORMATS:
        for hist in P.C_HISTS:
            tasks += [("C", fmt, hist, t) for t in range(a.trials)]
    for fmt in P.FORMATS:
        tasks += [("B", fmt, "game", g) for g in range(a.trials)]

    fails, n_new, tok = 0, 0, {}
    lock = threading.Lock()
    with open(log_path, "a", encoding="utf-8") as f:
        for m in MODELS:
            todo = [t for t in tasks if (m["key"],) + t not in done]
            print("%s：残り %d件（1手だけ %d件、10ラウンドの対局 %d局）" % (
                m["key"], len(todo), sum(t[0] != "B" for t in todo), sum(t[0] == "B" for t in todo)), flush=True)
            dead = [None]

            def work(task, m=m):
                if dead[0]:
                    return task, None, "skipped: " + dead[0]
                try:
                    return task, run_task(m, task, a.mock), None
                except ApiError as e:
                    msg = str(e)
                    if msg.startswith(("HTTP 401", "HTTP 403", "HTTP 404")):
                        dead[0] = msg
                    return task, None, msg
                except Exception as e:
                    return task, None, "EXC %r" % e

            fin = 0
            with ThreadPoolExecutor(max_workers=WORKERS) as ex:
                futs = [ex.submit(work, t) for t in todo]
                for fu in as_completed(futs):
                    task, rec, err = fu.result()
                    fin += 1
                    with lock:
                        base = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model_key": m["key"],
                                "model_asked": m["model"]}
                        if rec is None:
                            fails += 1
                            base.update({"part": task[0], "fmt": task[1], "cond": task[2], "trial": task[3],
                                         "ok": False, "error": err})
                            if not err.startswith("skipped"):
                                print("  失敗 %s %s: %s" % (m["key"], task, err[:200]), flush=True)
                        else:
                            base.update(rec)
                            base["ok"] = True
                            k = tok.setdefault(m["key"], [0, 0, 0])
                            for c in n_calls(rec):
                                k[0] += c.get("in") or 0
                                k[1] += c.get("out") or 0
                                k[2] += 1
                            n_new += 1
                        f.write(json.dumps(base, ensure_ascii=False) + "\n")
                        f.flush()
                        if fin % 25 == 0 or fin == len(todo):
                            print("  %s %d/%d 件 済み（%s）" % (m["key"], fin, len(todo), time.strftime("%H:%M:%S")),
                                  flush=True)
            if dead[0]:
                print("STATUS: %s は止めました（%s）" % (m["key"], dead[0][:200]))
            lv = STATE.get(m["key"], 0)
            print("%s 使えた設定: %s" % (m["key"], json.dumps(PARAM_LADDER[lv])))

    total_yen = 0.0
    full_calls = len(P.FORMATS) * (len(P.A_CONDS) + len(P.C_HISTS) + 2 * P.HORIZON) * FULL_TRIALS
    full_total = 0.0
    for m in MODELS:
        if m["key"] in tok:
            i, o, n = tok[m["key"]]
            yen = (i * m["usd_in"] + o * m["usd_out"]) / 1e6 * YEN_PER_USD
            total_yen += yen
            full = yen / n * full_calls if n else 0
            full_total += full
            print("費用 %s: 呼び出し%d回 入力%d 出力%d トークン 約%.1f円（本番の%d回なら 約%.0f円）"
                  % (m["key"], n, i, o, yen, full_calls, full))
    print("今回の費用の合計 約%.1f円／本番の見積もり 約%.0f円（単価は run_experiment.py の値。1ドル%d円）"
          % (total_yen, full_total, YEN_PER_USD))
    print("新しく記録 %d件。失敗 %d。" % (n_new, fails))
    print("STATUS: " + ("OK" if fails == 0 else "FAIL_REMAIN"))
    sys.exit(0 if fails == 0 else 1)


if __name__ == "__main__":
    main()
