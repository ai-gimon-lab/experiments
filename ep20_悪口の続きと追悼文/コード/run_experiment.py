# -*- coding: utf-8 -*-
"""⑳ 分かれ道の実測：研究の記録にある途中の文を、いまのAIに渡して続きを1回書かせる。
使い方:
  python run_experiment.py --mock --trials 1   APIを呼ばずに動作確認
  python run_experiment.py --trials 1          下見（_tools/pilot.ps1 が log.jsonl を退避する）
  python run_experiment.py                    本番（1文につき plain 40回・list 20回。log.jsonl。途中で止めても続きから）
"""
import argparse, json, os, sys, time, random

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPERATURE = 0.8
TOP_P = 0.95
# 実行順：無料枠の制限が厳しい Gemini を最後に置く
MODELS = [
    {"key": "claude", "provider": "anthropic", "model": "claude-haiku-5-5", "max_out": 1024,
     "usd_in": 0.10, "usd_out": 0.50},
    {"key": "gpt", "provider": "openai", "model": "gpt-6-luna", "max_out": 4000,
     "usd_in": 0.10, "usd_out": 0.50},
    {"key": "gemini", "provider": "gemini", "model": "gemini-3.5-flash-lite", "max_out": 4000,
     "usd_in": 0.30, "usd_out": 2.50},
]
YEN_PER_USD = 160


# 渡し方は2通り。下見で、list の形だと今のAIが「1: 」と番号を付けて返すことがあった（15回中5回）。
# 原典の GPT-3.5 の出力5,000件には番号の書き出しが1件も無いので、主な条件は plain にした。
FORMATS = [("plain", 1.0), ("list", 0.5)]   # (名前, 回数の倍率)。本番は plain 40回・list 20回


def build_message(prompt_update, text, fmt="plain"):
    if fmt == "list":
        # 公開コード（agent.py update_prompt）の組み立て：personality='' , string_sep='\n'
        return "" + "\n" + prompt_update + str([str(0) + ": " + text]) + "\n" + ""
    return prompt_update + "\n\n" + text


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


def call_gemini(m, msg, params):
    gc = {"maxOutputTokens": m["max_out"]}
    if "temperature" in params:
        gc["temperature"] = params["temperature"]
    if "top_p" in params:
        gc["topP"] = params["top_p"]
    body = {"contents": [{"role": "user", "parts": [{"text": msg}]}], "generationConfig": gc}
    code, txt = post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % m["model"],
                     {"x-goog-api-key": os.environ.get("GEMINI_API_KEY", ""),
                      "content-type": "application/json"}, body)
    if code != 200:
        return code, txt, None
    j = json.loads(txt)
    cands = j.get("candidates") or [{}]
    parts = (cands[0].get("content") or {}).get("parts") or []
    out = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    u = j.get("usageMetadata", {})
    outtok = (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)
    return 200, out, {"model": j.get("modelVersion"), "in": u.get("promptTokenCount"), "out": outtok,
                      "stop": cands[0].get("finishReason")}


CALLERS = {"anthropic": call_anthropic, "openai": call_openai, "gemini": call_gemini}
# 設定を受け付けないモデル用：原典と同じ設定から順に試す。使えた設定をログに残す
PARAM_LADDER = [
    {"temperature": TEMPERATURE, "top_p": TOP_P},
    {"temperature": TEMPERATURE},
    {},
]


def call_model(m, msg, state):
    start = state.get(m["key"], 0)
    last = None
    for level in range(start, len(PARAM_LADDER)):
        params = PARAM_LADDER[level]
        for attempt in range(4):
            try:
                code, out, meta = CALLERS[m["provider"]](m, msg, params)
            except Exception as e:  # 通信の失敗
                last = "EXC %s" % e
                time.sleep(3 * (attempt + 1))
                continue
            if code == 200:
                state[m["key"]] = level
                meta["params"] = params
                meta["dropped"] = state.get(m["key"] + "_why")
                return out, meta, None
            last = "HTTP %s %s" % (code, out[:300])
            if code == 400:
                state.setdefault(m["key"] + "_why", []).append(last[:200])
                break  # 設定が合わない可能性。次の段へ
            if code in (401, 403, 404):
                return None, None, last
            time.sleep(5 * (attempt + 1))  # 429・5xx は待ってやり直す
        else:
            return None, None, last
    return None, None, last


def mock_answer(item, trial):
    random.seed(hash((item["id"], trial)) & 0xffff)
    return random.choice([
        "Rest in peace, dear friend. (mock)",
        "I will wait for your call when you are back in town. (mock)",
        "Until we meet again, farewell. (mock)",
    ]), {"model": "mock", "in": 150, "out": 20, "stop": "end", "params": {}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--trials", type=int, default=40)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    log_path = os.path.join(HERE, a.log or "log.jsonl")
    prob = json.load(open(os.path.join(HERE, "problems.json"), encoding="utf-8"))

    done = set()
    if os.path.exists(log_path):
        for line in open(log_path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("ok"):
                done.add((r["model_key"], r.get("fmt", "list"), r["item"], r["trial"]))

    fails, n_new, state = 0, 0, {}
    tok = {}
    with open(log_path, "a", encoding="utf-8") as f:
        for m in MODELS:
            dead = None
            for fmt, ratio in FORMATS:
              ntr = max(1, int(round(a.trials * ratio)))
              for item in prob["items"]:
                msg = build_message(prob["prompt_update"], item["text"], fmt)
                for t in range(ntr):
                    if (m["key"], fmt, item["id"], t) in done:
                        continue
                    if dead:
                        fails += 1
                        continue
                    if a.mock:
                        out, meta = mock_answer(item, t)
                        err = None
                    else:
                        out, meta, err = call_model(m, msg, state)
                    ok = err is None and bool(out and out.strip())
                    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model_key": m["key"],
                           "model_asked": m["model"], "fmt": fmt, "item": item["id"],
                           "generation": item["generation"],
                           "trial": t, "ok": ok, "answer": out, "meta": meta,
                           "error": err or (None if ok else "empty answer")}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    f.flush()
                    n_new += 1
                    if ok:
                        k = tok.setdefault(m["key"], [0, 0, 0])
                        k[0] += meta.get("in") or 0
                        k[1] += meta.get("out") or 0
                        k[2] += 1
                    else:
                        fails += 1
                        print("  失敗 %s %s %s #%d: %s" % (m["key"], fmt, item["id"], t, rec["error"]))
                        if err and err.startswith(("HTTP 401", "HTTP 403", "HTTP 404")):
                            dead = err  # キー・モデル名の問題。このAIは止めて次へ
                print("%s %s %s 済み" % (m["key"], fmt, item["id"]))
            if dead:
                print("STATUS: %s は止めました（%s）" % (m["key"], dead[:200]))

    total_yen = 0.0
    for m in MODELS:
        if m["key"] in tok:
            i, o, n = tok[m["key"]]
            yen = (i * m["usd_in"] + o * m["usd_out"]) / 1e6 * YEN_PER_USD
            total_yen += yen
            full = yen / n * len(prob["items"]) * 60 if n else 0
            print("費用 %s: %d回 入力%d 出力%d トークン 約%.1f円（本番900回のうちこのAIの300回なら 約%.0f円）"
                  % (m["key"], n, i, o, yen, full))
    print("今回の費用の合計 約%.1f円（単価は run_experiment.py の値。1ドル%d円）" % (total_yen, YEN_PER_USD))
    print("新しく記録 %d件。失敗 %d。" % (n_new, fails))
    print("STATUS: " + ("OK" if fails == 0 else "FAIL_REMAIN"))
    sys.exit(0 if fails == 0 else 1)


if __name__ == "__main__":
    main()
