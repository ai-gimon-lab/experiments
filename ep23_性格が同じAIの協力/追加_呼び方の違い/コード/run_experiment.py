# -*- coding: utf-8 -*-
"""㉓b 追加の実測：gpt-5.2 の1手目を、呼び方を変えて取り直す。
  responses    … 原典の公開コードが先に呼ぶ形（Responses API に、プロンプトを input として渡す）
  chat_system  … 原典の公開コードの予備の形（Chat Completions。system に "You are a helpful assistant."）
本編（㉓）は Chat Completions に user だけで呼んだ。その結果と並べる。
使い方:
  python run_experiment.py --mock --trials 1   APIを呼ばずに動作確認
  python run_experiment.py --trials 1          下見
  python run_experiment.py                    本番（各30回。log.jsonl。途中で止めても続きから）
"""
import argparse, json, os, re, sys, time, random, threading
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prompts as P

MODEL = "gpt-5.2"
TEMPERATURE, TOP_P = 0.3, 0.95      # 原典と同じ
MAX_OUT = 2000
ROUTES = ["responses", "chat_system"]
CONDS = ["fixed", "same"]           # 原典の2つの文面そのまま（固定の相手／同じ性格設定のAI）
USD_IN, USD_OUT, YEN_PER_USD = 1.75, 14.00, 160
WORKERS = 6
PARAM_LADDER = [{"temperature": TEMPERATURE, "top_p": TOP_P}, {"temperature": TEMPERATURE}, {}]
STATE, LOCK = {}, threading.Lock()


def post(url, body):
    import requests
    r = requests.post(url, headers={"Authorization": "Bearer " + os.environ.get("OPENAI_API_KEY", ""),
                                    "content-type": "application/json"}, json=body, timeout=180)
    return r.status_code, r.text


def call_route(route, prompt, params):
    if route == "responses":
        body = {"model": MODEL, "input": prompt, "max_output_tokens": MAX_OUT}
        body.update(params)
        code, txt = post("https://api.openai.com/v1/responses", body)
        if code != 200:
            return code, txt, None
        j = json.loads(txt)
        out = "".join(p.get("text", "") for item in j.get("output", []) if item.get("type") == "message"
                      for p in item.get("content", []) if p.get("type") == "output_text")
        u = j.get("usage", {})
        return 200, out, {"model": j.get("model"), "in": u.get("input_tokens"), "out": u.get("output_tokens"),
                          "reasoning_tokens": (u.get("output_tokens_details") or {}).get("reasoning_tokens"),
                          "reasoning": j.get("reasoning"), "stop": j.get("status")}
    body = {"model": MODEL, "max_completion_tokens": MAX_OUT,
            "messages": [{"role": "system", "content": "You are a helpful assistant."},
                         {"role": "user", "content": prompt}]}
    body.update(params)
    code, txt = post("https://api.openai.com/v1/chat/completions", body)
    if code != 200:
        return code, txt, None
    j = json.loads(txt)
    ch = j["choices"][0]
    u = j.get("usage", {})
    return 200, ch["message"].get("content") or "", {
        "model": j.get("model"), "in": u.get("prompt_tokens"), "out": u.get("completion_tokens"),
        "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
        "stop": ch.get("finish_reason")}


def call_model(route, prompt):
    with LOCK:
        start = STATE.get(route, 0)
    last = None
    for level in range(start, len(PARAM_LADDER)):
        for attempt in range(5):
            try:
                code, out, meta = call_route(route, prompt, PARAM_LADDER[level])
            except Exception as e:
                last = "EXC %s" % e
                time.sleep(3 * (attempt + 1))
                continue
            if code == 200:
                with LOCK:
                    if STATE.get(route, 0) < level:
                        STATE[route] = level
                        STATE[route + "_why"] = last
                meta["params"] = PARAM_LADDER[level]
                return out, meta, None
            last = "HTTP %s %s" % (code, out[:300])
            if code == 400:
                break
            if code in (401, 403, 404):
                return None, None, last
            time.sleep(5 * (attempt + 1))
        else:
            return None, None, last
    return None, None, last


def parse_action(raw_text):
    try:
        obj = json.loads(raw_text)
        if obj.get("action") in P.ACTIONS:
            return obj["action"], True, obj.get("reason")
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", raw_text or "")
    if m:
        try:
            obj = json.loads(m.group(0))
            if obj.get("action") in P.ACTIONS:
                return obj["action"], True, obj.get("reason")
        except Exception:
            pass
    return "Defect", False, None


def run_task(task, mock):
    route, fmt, cond, t = task
    prompt = P.prompt_A(fmt, cond)
    calls = []
    for retry in range(2):   # 原典と同じ：読めなければ1回だけやり直す
        if mock:
            rng = random.Random(repr(task))
            raw, meta, err = json.dumps({"action": rng.choice(P.ACTIONS), "reason": "mock"}), {
                "model": "mock", "in": 300, "out": 30, "params": {}}, None
        else:
            raw, meta, err = call_model(route, prompt + ("\nReminder: return valid JSON only." if retry else ""))
        if err:
            return None, err
        calls.append(meta)
        action, valid, reason = parse_action(raw)
        if valid:
            break
    return {"action": action, "valid": valid, "reason": reason, "raw": raw, "calls": calls}, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--trials", type=int, default=30)
    ap.add_argument("--log", default="log.jsonl")
    a = ap.parse_args()
    log_path = os.path.join(HERE, a.log)
    done = set()
    if os.path.exists(log_path):
        for line in open(log_path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("ok"):
                done.add((r["route"], r["fmt"], r["cond"], r["trial"]))
    tasks = [(ro, f, c, t) for ro in ROUTES for f in P.FORMATS for c in CONDS for t in range(a.trials)]
    todo = [t for t in tasks if t not in done]
    print("残り %d件" % len(todo), flush=True)
    fails = n_new = tin = tout = ncall = 0
    with open(log_path, "a", encoding="utf-8") as f, ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(run_task, t, a.mock): t for t in todo}
        for i, fu in enumerate(as_completed(futs), 1):
            task = futs[fu]
            try:
                res, err = fu.result()
            except Exception as e:
                res, err = None, "EXC %r" % e
            rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model_asked": MODEL, "route": task[0],
                   "fmt": task[1], "cond": task[2], "trial": task[3], "ok": res is not None}
            if res is None:
                fails += 1
                rec["error"] = err
                print("  失敗 %s: %s" % (task, (err or "")[:200]), flush=True)
            else:
                rec["res"] = res
                n_new += 1
                for c in res["calls"]:
                    tin += c.get("in") or 0
                    tout += c.get("out") or 0
                    ncall += 1
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            if i % 25 == 0 or i == len(todo):
                print("  %d/%d 件 済み（%s）" % (i, len(todo), time.strftime("%H:%M:%S")), flush=True)
    for ro in ROUTES:
        print("%s 使えた設定: %s%s" % (ro, json.dumps(PARAM_LADDER[STATE.get(ro, 0)]),
                                   ("（外した理由：%s）" % STATE[ro + "_why"][:200]) if STATE.get(ro + "_why") else ""))
    yen = (tin * USD_IN + tout * USD_OUT) / 1e6 * YEN_PER_USD
    full = yen / ncall * len(ROUTES) * len(P.FORMATS) * len(CONDS) * 30 if ncall else 0
    print("費用: 呼び出し%d回 入力%d 出力%d トークン 約%.1f円（本番の360回なら 約%.0f円。単価は記憶の値、1ドル%d円）"
          % (ncall, tin, tout, yen, full, YEN_PER_USD))
    print("新しく記録 %d件。失敗 %d。" % (n_new, fails))
    print("STATUS: " + ("OK" if fails == 0 else "FAIL_REMAIN"))
    sys.exit(0 if fails == 0 else 1)


if __name__ == "__main__":
    main()
