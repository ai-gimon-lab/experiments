# -*- coding: utf-8 -*-
"""AIの分身と世論調査（シート㉔）：共通部品

内閣府「社会意識に関する世論調査（令和7年10月調査）」の問14「社会全体の満足度」を、
内閣府の回答者と同じ性×年代の人数（1,732人）の架空の回答者に答えさせる。
文面は Pew Research Center（2026-09-30）付録Aのプロンプトの訳（prompts.py）。
実在の人の分身ではない（個票は公開されていない）。Pew の実験の再現でもない。

聞き方：A ふつうに答える（1人1回）／B 見込みを%で答える（1人1回）／C 同じ人に10回（60人）
"""
import datetime, json, os, re, unicodedata
import requests
import prompts as pr

HERE = os.path.dirname(os.path.abspath(__file__))

MODELS = {
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-6-luna",
    "gemini": "gemini-3.5-flash-lite",
}
PROVIDERS = ["anthropic", "openai", "gemini"]
C_REPS = 10
# 温度も考える機能も各社の既定のまま。考えてから答える型でも切れないよう、出力の上限は広く取る
MAX_TOKENS = {"anthropic": 2000, "openai": 2000, "gemini": 2000}

# 100万トークンあたりの定価（ドル）。⑭の common.py と同じ値。本番はバッチで半額
PRICE = {"anthropic": (0.10, 0.50), "openai": (0.10, 0.50), "gemini": (0.30, 2.50)}
YEN_PER_DOLLAR = 160

PERSONS = json.load(open(os.path.join(HERE, "personas.json"), encoding="utf-8"))
PERSON = {p["id"]: p for p in PERSONS}
CELLS = [f"{s} {a}" for s in ("男性", "女性") for a in ("18～29歳", "30～39歳", "40～49歳", "50～59歳", "60～69歳", "70歳以上")]
# 下見：各区分から1人（C に選ばれた人の中で id が一番小さい人）
PILOT_IDS = sorted(min(p["id"] for p in PERSONS if p.get("C") and p["区分"] == c) for c in CELLS)


def jobs(ids=None, c_reps=C_REPS):
    """(job_id, person_id, 聞き方, 回)"""
    out = []
    for p in PERSONS:
        if ids and p["id"] not in ids:
            continue
        out.append((f"{p['id']}_A1", p["id"], "A", 1))
        out.append((f"{p['id']}_B1", p["id"], "B", 1))
        if p.get("C"):
            for t in range(1, c_reps + 1):
                out.append((f"{p['id']}_C{t:02d}", p["id"], "C", t))
    return out


def user_message(person_id, kind):
    p = PERSON[person_id]
    return pr.build_estimate(p) if kind == "B" else pr.build_answer(p)


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def key(name):
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f"{name} がない")
    return v


# ---------- リクエスト（温度は既定。システムの文は使わず、Pew の文面を1通にまとめて送る） ----------
def body(provider, kind, text):
    if provider == "anthropic":
        return {"model": MODELS[provider], "max_tokens": MAX_TOKENS[provider],
                "messages": [{"role": "user", "content": text}]}
    if provider == "openai":
        return {"model": MODELS[provider], "max_completion_tokens": MAX_TOKENS[provider],
                "messages": [{"role": "user", "content": text}]}
    return {"contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {"maxOutputTokens": MAX_TOKENS[provider]}}


def parse(provider, j):
    if provider == "anthropic":
        text = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
        u = j.get("usage") or {}
        kinds = "+".join(str(b.get("type")) for b in j.get("content", []))
        return text, f"{j.get('stop_reason')}[{kinds}]", j.get("model"), u.get("input_tokens"), u.get("output_tokens")
    if provider == "openai":
        ch = j["choices"][0]
        u = j.get("usage") or {}
        return (ch["message"].get("content") or "", ch.get("finish_reason"), j.get("model"),
                u.get("prompt_tokens"), u.get("completion_tokens"))
    cand = (j.get("candidates") or [{}])[0]
    parts = cand.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    u = j.get("usageMetadata") or {}
    out = (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)
    return text, cand.get("finishReason"), j.get("modelVersion"), u.get("promptTokenCount"), out


def call_sync(provider, kind, text):
    b = body(provider, kind, text)
    if provider == "anthropic":
        r = requests.post("https://api.anthropic.com/v1/messages",
                          headers={"x-api-key": key("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01",
                                   "content-type": "application/json"}, json=b, timeout=300)
    elif provider == "openai":
        r = requests.post("https://api.openai.com/v1/chat/completions",
                          headers={"Authorization": f"Bearer {key('OPENAI_API_KEY')}",
                                   "content-type": "application/json"}, json=b, timeout=300)
    else:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODELS[provider]}:generateContent",
                          headers={"x-goog-api-key": key("GEMINI_API_KEY"), "content-type": "application/json"},
                          json=b, timeout=300)
    if r.status_code != 200:
        raise requests.HTTPError(f"{r.status_code} {r.text[:600]}", response=r)
    return parse(provider, r.json())


# ---------- 答えの読み取り ----------
ANY_RE = re.compile(r"(?<![0-9])([0-4])(?![0-9])")
OBJ_RE = re.compile(r"\{[^{}]*\}", re.S)


def classify_answer(text):
    """A・C：(番号 '0'〜'4' または None, 'ok' か 'unparsed')。
    文中の 0〜4 の数字が1種類だけのときに限りそれを採る（「1か2」のような答えは読めないとする）"""
    t = unicodedata.normalize("NFKC", text or "").replace("*", "").replace("`", "").strip()
    hits = set(ANY_RE.findall(t))
    if len(hits) == 1:
        return hits.pop(), "ok"
    return None, "unparsed"


def classify_estimate(text):
    """B：({'1':%, '2':%, '3':%, '4':%, '0':%} を合計100にそろえた値 または None, 状態, 元の合計)"""
    t = unicodedata.normalize("NFKC", text or "")
    for m in OBJ_RE.findall(t):
        try:
            o = json.loads(m)
        except Exception:
            continue
        try:
            v = {k: float(o.get(k, 0) or 0) for k in ("1", "2", "3", "4", "0")}
        except Exception:
            continue
        s = sum(v.values())
        if s <= 0 or any(x < 0 for x in v.values()):
            continue
        return {k: round(100 * x / s, 3) for k, x in v.items()}, "ok", s
    return None, "unparsed", None


# ---------- ログ ----------
def record(log_path, provider, job, parsed, via, extra=None):
    job_id, pid, kind, rep = job
    text, stop, served, tin, tout = parsed
    p = PERSON[pid]
    rec = {"time": now(), "provider": provider, "model": MODELS[provider], "model_served": served,
           "job": job_id, "status": "ok", "via": via, "person": pid, "cell": p["区分"], "sex": p["性別"],
           "age": p["年齢"], "region": p["地域ブロック"], "city": p["都市区分"], "kind": kind, "rep": rep,
           "stop": stop, "in_tokens": tin, "out_tokens": tout, "response": text}
    if kind == "B":
        est, res, raw_sum = classify_estimate(text)
        rec.update({"estimate": est, "result": res, "raw_sum": raw_sum})
    else:
        a, res = classify_answer(text)
        rec.update({"answer": a, "result": res})
    if extra:
        rec.update(extra)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def log_error(log_path, provider, job_id, msg, via):
    rec = {"time": now(), "provider": provider, "model": MODELS[provider], "job": job_id,
           "status": "error", "via": via, "error": str(msg)[:800]}
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_ok(log_path):
    """(provider, job) → 最後の成功記録"""
    last = {}
    if os.path.exists(log_path):
        for line in open(log_path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("status") == "ok":
                last[(r["provider"], r["job"])] = r
    return last


def usable(rec):
    """作り直しが要らない記録か（読めない答えは、読めないまま1回として残す。作り直さない）"""
    return rec is not None
