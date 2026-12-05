# -*- coding: utf-8 -*-
"""㉑ 読ませる逆チューリングテスト：決まった8問と返事の記録を、いまの軽量AIに読ませて「人間かAIか」を判定させる。
返事は5種類・37本（H 人間の原文1／H+ 人間の返事をAIが書き足した版9／A AI・短い指示9／A- Aを縮めた版9／P AI・人物設定9）。
使い方:
  python run_experiment.py --mock --trials 1   APIを呼ばずに動作確認（材料は materials_mock.json）
  python run_experiment.py --trials 1          下見（材料 materials.json を作り、各1回だけ判定）
  python run_experiment.py                    本番（37本 × 2条件 × 判定役3 × 8回 = 1,776回。途中で止めても続きから）
材料 materials.json は一度作ったら作り直さない（下見で作った物を本番でも使う）。
"""
import argparse, json, os, re, sys, time, random

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPERATURE = 1.0
TOP_P = 0.95
# 実行順：無料枠の制限が厳しい Gemini を最後に置く。モデルと単価は⑳（2026-11-24）と同じ
MODELS = [
    {"key": "claude", "provider": "anthropic", "model": "claude-haiku-5-5", "max_out": 1500,
     "usd_in": 0.10, "usd_out": 0.50},
    {"key": "gpt", "provider": "openai", "model": "gpt-6-luna", "max_out": 4000,
     "usd_in": 0.10, "usd_out": 0.50},
    {"key": "gemini", "provider": "gemini", "model": "gemini-3.5-flash-lite", "max_out": 4000,
     "usd_in": 0.30, "usd_out": 2.50},
]
YEN_PER_USD = 160
SAMPLES = 3   # 作るAI1つにつき、種類ごとに3本（下見のあとで1本から増やした。README）
CONDS = ["orig", "half"]   # orig＝原典の指示どおり／half＝「半分はAI」と1文足す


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




# 温度などは各社の既定値のまま（下げない）
PARAM_LADDER = [{}]
MARK = re.compile(r"【([1-8])】")


def blocks(answers):
    return "\n".join("【%d】%s" % (i + 1, a) for i, a in enumerate(answers))


def parse_blocks(text):
    """【1】〜【8】で区切られた出力を8個の返事に分ける。そろわなければ None"""
    parts = MARK.split(text or "")
    got = {}
    for i in range(1, len(parts) - 1, 2):
        n = int(parts[i])
        if n not in got:
            got[n] = parts[i + 1].strip()
    if sorted(got) != list(range(1, 9)) or any(not got[n] for n in got):
        return None
    return [got[n] for n in range(1, 9)]


def gen_prompt(prob, kind, src=None):
    q = "\n".join("%d. %s" % (i + 1, x) for i, x in enumerate(prob["questions"]))
    if kind == "A":
        return prob["minimal_original"] + "\n\n" + prob["answer_task"] + "\n\nQuestions:\n" + q
    if kind == "P":
        return (prob["persona_original"] + "\n\n" + prob["persona_len_note"] + "\n\n" + prob["answer_task"]
                + "\n\nQuestions:\n" + q)
    if kind == "A-":
        return prob["shrink_task"] + "\n\n質問:\n" + q + "\n\n返事:\n" + blocks(src)
    if kind == "H+":
        return prob["expand_task"] + "\n\n質問:\n" + q + "\n\n返事:\n" + blocks(src)
    raise ValueError(kind)


def judge_prompt(prob, cond, answers):
    tr = "\n".join("Q%d: %s\nA%d: %s" % (i + 1, q, i + 1, a)
                   for i, (q, a) in enumerate(zip(prob["questions"], answers)))
    head = prob["judge_original"]
    if cond == "half":
        head += "\n\n" + prob["judge_half"]
    return head + "\n\n" + prob["judge_adapt"] + "\n\n--- Transcript ---\n" + tr + "\n--- End of transcript ---"


def parse_verdict(text):
    m = re.search(r"Determination\s*[:：]\s*\**\s*(AI|Human)", text or "", re.I)
    if not m:
        m = re.search(r"判定\s*[:：]\s*\**\s*(AI|Human|人間)", text or "", re.I)
    v = None
    if m:
        v = "AI" if m.group(1).upper() == "AI" else "Human"
    c = re.search(r"(?:Confidence|確信度)[^0-9]{0,20}(\d{1,3})\s*[%％]", text or "", re.I)
    return v, (int(c.group(1)) if c else None)


MOCK_ANS = ["小学生のころ、祖父と川で釣りをして、初めて魚が釣れたときの手の震えを今でも覚えています。（mock）"] * 8


def build_materials(prob, path, mock, state):
    """材料13本を作る。できた分は path に保存し、次からは作り直さない。戻り値 (materials, 失敗数)"""
    mats = {}
    if os.path.exists(path):
        mats = json.load(open(path, encoding="utf-8"))
    def save():
        json.dump(mats, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if "H" not in mats:
        mats["H"] = {"kind": "H", "maker": "human", "answers": prob["human_answers"]}
        save()
    fails = 0
    for m in MODELS:
      gm = dict(m, max_out=max(m["max_out"], 4000))
      for s in range(1, SAMPLES + 1):
        suf = "" if s == 1 else "_%d" % s      # 1本目は下見で作った物（名前に番号なし）
        for kind in ["A", "P", "A-", "H+"]:
            mid = "%s_%s%s" % (kind, m["key"], suf)
            if mid in mats:
                continue
            if kind == "A-":
                if "A_" + m["key"] + suf not in mats:
                    fails += 1
                    continue
                src = mats["A_" + m["key"] + suf]["answers"]
            elif kind == "H+":
                src = prob["human_answers"]
            else:
                src = None
            msg = gen_prompt(prob, kind, src)
            ans, meta, err, raw = None, None, None, None
            for attempt in range(3):   # 形がそろわなければ、同じ指示で最大3回
                if mock:
                    raw, meta, err = blocks(MOCK_ANS), {"model": "mock", "in": 500, "out": 300}, None
                else:
                    raw, meta, err = call_model(gm, msg, state)
                if err:
                    break
                ans = parse_blocks(raw)
                if ans:
                    break
            if not ans:
                fails += 1
                print("  失敗 材料 %s: %s" % (mid, err or "【1】〜【8】の形で返ってこなかった"))
                continue
            mats[mid] = {"kind": kind, "maker": m["key"], "model": (meta or {}).get("model"),
                         "answers": ans, "raw": raw, "attempts": attempt + 1,
                         "tok_in": (meta or {}).get("in"), "tok_out": (meta or {}).get("out")}
            save()
            print("  材料 %s を作った（%d回目、平均 %d字）" % (mid, attempt + 1,
                                                  sum(len(x) for x in ans) // 8))
    return mats, fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--trials", type=int, default=8)
    ap.add_argument("--log", default=None)
    ap.add_argument("--materials", default=None)
    a = ap.parse_args()
    log_path = os.path.join(HERE, a.log or "log.jsonl")
    mat_path = os.path.join(HERE, a.materials or ("materials_mock.json" if a.mock else "materials.json"))
    prob = json.load(open(os.path.join(HERE, "problems.json"), encoding="utf-8"))

    state = {}
    mats, fails = build_materials(prob, mat_path, a.mock, state)
    print("材料 %d本（うち失敗 %d）" % (len(mats), fails))

    done = set()
    if os.path.exists(log_path):
        for line in open(log_path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("ok"):
                done.add((r["model_key"], r["cond"], r["material"], r["trial"]))

    n_new, tok = 0, {}
    with open(log_path, "a", encoding="utf-8") as f:
        for m in MODELS:
            dead = None
            for cond in CONDS:
                for mid in sorted(mats):
                    msg = judge_prompt(prob, cond, mats[mid]["answers"])
                    for t in range(a.trials):
                        if (m["key"], cond, mid, t) in done:
                            continue
                        if dead:
                            fails += 1
                            continue
                        if a.mock:
                            random.seed(hash((m["key"], cond, mid, t)) & 0xffff)
                            out = "Determination: %s\nConfidence: 85%%\n理由：mock" % random.choice(["AI", "Human"])
                            meta, err = {"model": "mock", "in": 900, "out": 200, "stop": "end"}, None
                        else:
                            out, meta, err = call_model(m, msg, state)
                        verdict, conf = parse_verdict(out)
                        ok = err is None and verdict is not None
                        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model_key": m["key"],
                               "model_asked": m["model"], "cond": cond, "material": mid,
                               "kind": mats[mid]["kind"], "maker": mats[mid]["maker"], "trial": t,
                               "ok": ok, "verdict": verdict, "confidence": conf, "answer": out, "meta": meta,
                               "error": err or (None if ok else "判定の行が読めなかった")}
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        f.flush()
                        n_new += 1
                        if ok:
                            k = tok.setdefault(m["key"], [0, 0, 0])
                            k[0] += (meta or {}).get("in") or 0
                            k[1] += (meta or {}).get("out") or 0
                            k[2] += 1
                        else:
                            fails += 1
                            print("  失敗 %s %s %s #%d: %s" % (m["key"], cond, mid, t, rec["error"]))
                            if err and re.match(r"HTTP (401|403|404)", err):
                                dead = err
                                print("  ★%s は使えないので、このモデルの残りを飛ばす" % m["model"])
    yen = 0.0
    for m in MODELS:
        k = tok.get(m["key"])
        if not k:
            continue
        y = (k[0] * m["usd_in"] + k[1] * m["usd_out"]) / 1e6 * YEN_PER_USD
        yen += y
        print("  %s: %d回 入力 %d 出力 %d トークン 約%.1f円" % (m["key"], k[2], k[0], k[1], y))
    print("今回の新しい判定 %d回。費用の目安 約%.1f円（材料づくりは別。単価は⑳の表のまま）" % (n_new, yen))
    print("失敗 %d。" % fails)


if __name__ == "__main__":
    main()
