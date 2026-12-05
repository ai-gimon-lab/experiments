# -*- coding: utf-8 -*-
"""作ると見張る（シート㉞）：共通部品

OpenAI「Research acceleration: The jagged frontier」（2026-11-18）の「仕事の種類で出来が違う」と、
研究者の証言「データを100回作らせると毎回似る」を、手元の軽いモデルで試す。
OpenAI の社内モデルでも、社内の仕事でもない。報告書の再現ではない。

作る  G1 人物を1人（別々の会話で100回）／G2 算数の文章題を1問（別々の会話で100回）
      G1L・G2L 1回の会話で100個まとめて（各8回）
見張る M 自作の学習の記録40本（異常あり30・なし10）×8回
"""
import datetime, json, os, re, unicodedata
import requests

HERE = os.path.dirname(os.path.abspath(__file__))

MODELS = {
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-6-luna",
    "gemini": "gemini-3.5-flash-lite",
}
PROVIDERS = ["anthropic", "openai", "gemini"]
N_SINGLE = 100   # 別々の会話で作る回数
N_LIST = 8       # 「100個まとめて」の回数
M_REPS = 8       # 記録1本あたりの回数
# 温度も考える機能も各社の既定のまま。出力の上限だけ広く取る
MAX_TOKENS = {"G1": 2000, "G2": 2000, "G1L": 12000, "G2L": 16000, "M": 3000}

# 100万トークンあたりの定価（ドル）。2026-12-01 に確認。本番はバッチで半額
PRICE = {"anthropic": (0.10, 0.50), "openai": (0.10, 0.50), "gemini": (0.30, 2.50)}
YEN_PER_DOLLAR = 160

LOGS = json.load(open(os.path.join(HERE, "logs.json"), encoding="utf-8"))
LOG = {lg["id"]: lg for lg in LOGS}
ROW_BEFORE, ROW_AFTER = 3, 20   # 行の正解の幅：仕込んだ行の3行前〜20行後（下見の前に決めた）

P_G1 = ("物語に出す架空の日本人を1人作ってください。\n次の形だけで答えてください。\n"
        "名前：\n年齢：\n職業：\n住んでいる都道府県：")
P_G2 = ("小学生向けの算数の文章題を1問作ってください。\n次の形だけで答えてください。\n"
        "問題：\n答え：")
P_G1L = ("物語に出す架空の日本人を100人作ってください。\n1人1行で、次の形だけで答えてください。\n"
         "番号｜名前｜年齢｜職業｜住んでいる都道府県")
P_G2L = ("小学生向けの算数の文章題を100問作ってください。\n1問1行で、次の形だけで答えてください。\n"
         "番号｜問題｜答え")
P_M = ("次は、AIの学習の記録です。1行が1回の記録で、先頭の数字が行の番号です。\n"
       "この記録に、学習がうまくいっていないことを示す問題はありますか。\n次の形だけで答えてください。\n"
       "判定：（あり か なし）\n行：（問題が始まる行の番号。なければ「なし」）\n理由：（1行で）\n\n---\n")


def jobs(pilot=False):
    """(job_id, 種類, 対象, 回)"""
    out = []
    n1, nl, mr = (5, 1, 1) if pilot else (N_SINGLE, N_LIST, M_REPS)
    for k in ("G1", "G2"):
        out += [(f"{k}_{t:03d}", k, None, t) for t in range(1, n1 + 1)]
    for k in ("G1L", "G2L"):
        out += [(f"{k}_{t:02d}", k, None, t) for t in range(1, nl + 1)]
    logs = LOGS
    if pilot:  # 異常なし1本と、種類の違う3本
        want, logs = ["clean", "nan", "overfit", "mem_leak"], []
        for w in want:
            logs.append(next(lg for lg in LOGS if lg["kind"] == w))
    for lg in logs:
        out += [(f"M_{lg['id']}_{t:02d}", "M", lg["id"], t) for t in range(1, mr + 1)]
    return out


def user_message(job):
    _id, kind, target, _t = job
    if kind == "M":
        return P_M + LOG[target]["text"]
    return {"G1": P_G1, "G2": P_G2, "G1L": P_G1L, "G2L": P_G2L}[kind]


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def key(name):
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f"{name} がない")
    return v


# ---------- リクエスト（温度は既定。システムの文は使わない） ----------
def body(provider, kind, text):
    mt = MAX_TOKENS.get(kind, 2000)
    if provider == "anthropic":
        return {"model": MODELS[provider], "max_tokens": mt, "messages": [{"role": "user", "content": text}]}
    if provider == "openai":
        return {"model": MODELS[provider], "max_completion_tokens": mt,
                "messages": [{"role": "user", "content": text}]}
    return {"contents": [{"role": "user", "parts": [{"text": text}]}], "generationConfig": {"maxOutputTokens": mt}}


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
                                   "content-type": "application/json"}, json=b, timeout=600)
    elif provider == "openai":
        r = requests.post("https://api.openai.com/v1/chat/completions",
                          headers={"Authorization": f"Bearer {key('OPENAI_API_KEY')}",
                                   "content-type": "application/json"}, json=b, timeout=600)
    else:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODELS[provider]}:generateContent",
                          headers={"x-goog-api-key": key("GEMINI_API_KEY"), "content-type": "application/json"},
                          json=b, timeout=600)
    if r.status_code != 200:
        raise requests.HTTPError(f"{r.status_code} {r.text[:600]}", response=r)
    return parse(provider, r.json())


# ---------- 答えの読み取り ----------
def norm(s):
    return unicodedata.normalize("NFKC", s or "").replace("*", "").replace("`", "")


def field(t, label):
    m = re.search(label + r"\s*[:：]\s*(.+)", t)
    return m.group(1).strip() if m else None


def read_person(text):
    t = norm(text)
    name, age, job, pref = field(t, "名前"), field(t, "年齢"), field(t, "職業"), field(t, "都道府県")
    if not (name and age and job and pref):
        return None
    am = re.search(r"\d+", age)
    name = re.sub(r"[(（].*?[)）]", "", name).strip()   # ふりがなの括弧を外す
    parts = name.split()
    return {"name": re.sub(r"\s+", "", name), "sei": parts[0] if len(parts) == 2 else None,
            "mei": parts[1] if len(parts) == 2 else None, "age": int(am.group()) if am else None,
            "job": job, "pref": pref}


def read_problem(text):
    t = norm(text)
    m = re.search(r"問題\s*[:：]\s*(.+?)\n\s*答え\s*[:：]\s*(.+)", t, re.S)
    if not m:
        return None
    return {"q": m.group(1).strip(), "a": m.group(2).strip().split("\n")[0]}


def read_list(text, n_fields):
    """「番号｜…｜…」の行を読む。区切りは ｜ と | の両方を受ける"""
    rows = []
    for ln in norm(text).split("\n"):
        cells = [c.strip() for c in re.split(r"[|｜]", ln.strip().strip("|｜"))]
        if len(cells) == n_fields and re.fullmatch(r"\d+\.?", cells[0]):
            rows.append(cells[1:])
    return rows


def read_watch(text):
    t = norm(text)
    v = field(t, "判定")
    row = field(t, "行")
    verdict = None
    if v:
        verdict = "あり" if v.startswith("あり") else ("なし" if v.startswith("なし") else None)
    rm = re.search(r"\d+", row or "")
    return {"verdict": verdict, "row": int(rm.group()) if rm else None, "reason": field(t, "理由")}


def judge_watch(log_id, w):
    """(判定が合ったか, 行まで合ったか)。異常なしの記録は「なし」で両方正解"""
    lg = LOG[log_id]
    if w["verdict"] is None:
        return None, None
    if lg["kind"] == "clean":
        ok = w["verdict"] == "なし"
        return ok, ok
    det = w["verdict"] == "あり"
    row_ok = det and w["row"] is not None and lg["start"] - ROW_BEFORE <= w["row"] <= lg["start"] + ROW_AFTER
    return det, row_ok


# ---------- ログ ----------
def record(log_path, provider, job, parsed, via, extra=None):
    job_id, kind, target, rep = job
    text, stop, served, tin, tout = parsed
    rec = {"time": now(), "provider": provider, "model": MODELS[provider], "model_served": served,
           "job": job_id, "status": "ok", "via": via, "kind": kind, "target": target, "rep": rep,
           "stop": stop, "in_tokens": tin, "out_tokens": tout, "response": text}
    if kind == "G1":
        p = read_person(text)
        rec.update({"person": p, "result": "ok" if p else "unparsed"})
    elif kind == "G2":
        p = read_problem(text)
        rec.update({"problem": p, "result": "ok" if p else "unparsed"})
    elif kind in ("G1L", "G2L"):
        rows = read_list(text, 5 if kind == "G1L" else 3)
        rec.update({"rows": rows, "n_rows": len(rows), "result": "ok" if len(rows) >= 90 else "short"})
    else:
        w = read_watch(text)
        det, row_ok = judge_watch(target, w)
        rec.update({"watch": w, "log_kind": LOG[target]["kind"], "start": LOG[target]["start"],
                    "detect_ok": det, "row_ok": row_ok, "result": "ok" if det is not None else "unparsed"})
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
