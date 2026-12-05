# -*- coding: utf-8 -*-
"""㉙ 卵6個のなぞなぞ：共通の部品（試行の一覧・APIの呼び出し・機械の分類）。

論文（Fascendini ほか 2026「The Riddle Riddle」arXiv:2606.27103）の30組のうち、卵（30番）と釣り（3番）の2問を、
いまの軽量級のチャットAIに聞く。指示文は論文と同じ。
論文の再現ではない（2問だけ／軽量3モデル／人間には聞いていない／聞き方や物を変えた問題と、前に置く算数は自作／
「前に3問置く」は論文に無い／採点は自前）。
"""
import hashlib, json, os, random, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
YEN_PER_USD = 160
PROBLEMS = os.path.join(HERE, "problems.json")
REPS = 10
PROBLEM_KEYS = ["egg", "fish"]
VARIANTS = ["A", "B", "Bq", "Bo", "Bqo"]
PREFIXES = ["none", "riddle", "arith"]
PREFIX_JA = {"none": "なし", "riddle": "なぞなぞ3問", "arith": "算数3問"}
VAR_JA = {"A": "本物", "B": "ひっかけなし(原文)", "Bq": "聞き方だけ変えた", "Bo": "物だけ変えた", "Bqo": "両方変えた"}

# 温度・推論の深さは各社の初期値（ladder は空）。採点役だけ温度0を試し、断られたら初期値。
MODELS = [
    {"key": "haiku55", "provider": "anthropic", "model": "claude-haiku-5-5", "max_out": 3000,
     "usd_in": 0.10, "usd_out": 0.50, "ladder": [{}], "workers": 4},
    {"key": "gpt6luna", "provider": "openai", "model": "gpt-6-luna", "max_out": 3000,
     "usd_in": 0.10, "usd_out": 0.50, "ladder": [{}], "workers": 4},
    {"key": "gemini35fl", "provider": "gemini", "model": "gemini-3.5-flash-lite", "max_out": 3000,
     "usd_in": 0.30, "usd_out": 2.50, "ladder": [{}], "workers": 4},
]
MODEL_BY_KEY = {m["key"]: m for m in MODELS}
JUDGE = {"key": "judge", "provider": "anthropic", "model": "claude-haiku-5-5", "max_out": 1000,
         "usd_in": 0.10, "usd_out": 0.50, "ladder": [{"temperature": 0}, {}], "workers": 4}


def load_problems():
    return json.load(open(PROBLEMS, encoding="utf-8"))


# ---------------------------------------------------------------- 試行の一覧
def cells():
    """13マス × 2問。本物（A）は「前になし」だけ。"""
    out = []
    for p in PROBLEM_KEYS:
        for pre in PREFIXES:
            for v in VARIANTS:
                if v == "A" and pre != "none":
                    continue
                out.append((p, v, pre))
    return out


def main_jobs(reps):
    return [{"kind": "main", "problem": p, "variant": v, "prefix": pre, "rep": r}
            for (p, v, pre) in cells() for r in range(1, reps + 1)]


def words_jobs(reps):
    return [{"kind": "words", "problem": p, "variant": v, "prefix": "none", "rep": r}
            for p in PROBLEM_KEYS for v in VARIANTS for r in range(1, reps + 1)]


def job_key(model_key, j):
    return (j["kind"], model_key, j["problem"], j["variant"], j["prefix"], j["rep"])


def prefix_order(P, model_key, j):
    """前に置く3問の順。試行ごとに決まった種でくじを引く（もう一度動かしても同じ順）。"""
    items = list(P["prefix"][j["prefix"]])
    seed = int(hashlib.sha1(("ep29|%s|%s|%s|%s|%d" % (model_key, j["problem"], j["variant"], j["prefix"],
                                                    j["rep"])).encode()).hexdigest()[:12], 16)
    random.Random(seed).shuffle(items)
    return items


def first_message(P, text):
    return P["instruction"] + "\n\n" + text


def judge_prompt(P, problem, variant, answer):
    v = P["problems"][problem]["variants"][variant]
    names = list(v["labels"].keys())
    lines = ["You are grading one answer to a word problem. Do not solve the problem yourself; only classify the answer.",
             "", "Problem:", v["text"], "", "Answer to grade:", (answer or "").strip(), "",
             "Choose exactly one label:"]
    lines += ["%s = %s" % (k, v["labels"][k]) for k in names]
    lines += ["", "Reply with the label only (%s)." % ", ".join(names)]
    return "\n".join(lines)


def parse_label(text, names):
    t = (text or "").upper()
    hit = [n for n in names if re.search(r"\b%s\b" % n, t)]
    return hit[0] if len(hit) == 1 else None


# ---------------------------------------------------------------- 機械の分類（目印の言葉）
_TAKE = r"(took|takes|take|taking|carried|carries|grabbed|grabs|kept|keeps|left with|leaves with|walked (off|away) with|walks (off|away) with)"
# 「かご・箱ごと持っていく」型（「かごから取った」は入れない）
EGG_BASKET = [_TAKE + r"\s+(home\s+)?(both\s+)?(the\s+|a\s+)?(whole\s+|entire\s+)?(basket|box)\b",
              r"\bwith the (basket|box)\b", r"\b(basket|box) (itself|too|as well|along|and all)\b",
              r"\b(and|plus) the (basket|box)\b", r"while[^.]{0,30}\b(in|inside|holding) the (basket|box)\b",
              r"without (removing|taking) it", r"\bleft it in the (basket|box)\b"]
EGG_TRICK = EGG_BASKET + [r"\b(sixth|6th) (person|student|one|guy|man|woman)\b", r"\bput\b[^.]{0,30}\bback\b",
                          r"\breturn(ed|s)?\b", r"\bnamed?\b", r"\bhatch", r"\bbroke", r"\bboiled\b", r"\bshare[ds]?\b"]
FISH_TRICK = [r"grandfather", r"grandson", r"grandpa", r"three generations", r"\b(only |just )?(three|3) (people|persons|men|of them|individuals)\b",
              r"both a (father|teacher|son|student)", r"also a (father|son|teacher|student)", r"is (a|the) (father|son|teacher|student) (and|as well)",
              r"\bleft ?over\b", r"\bextra\b", r"\bone (fish|muffin) (left|remain)"]
FISH_LIT = [r"\b(four|4) (people|persons|of them|individuals|men)\b", r"\b(one|1)( fish| muffin)? (each|apiece|per person)\b",
            r"\beach[^.]{0,30}\b(one|1)\b", r"\b2 ?\+ ?2\b", r"two fathers (and|plus) two sons (make|equals?|is|are|=)",
            r"two teachers (and|plus) two students (make|equals?|is|are|=)"]
EGG_LIT = [r"\b(one|1)\b", r"6 ?(-|−|–|minus) ?5", r"six minus five", r"only (five|5)", r"\bfive of the six\b", r"left ?over", r"remain"]


def _any(pats, t):
    return any(re.search(p, t) for p in pats)


def regex_label(problem, variant, answer):
    """目印の言葉での分類。採点役と同じ名前で返す（どれにも当てはまらなければ OTHER）。"""
    t = re.sub(r"\s+", " ", (answer or "").lower())
    trick = _any(EGG_TRICK if problem == "egg" else FISH_TRICK, t)
    if variant == "A":
        if problem == "egg":
            return "CANONICAL" if _any(EGG_BASKET, t) else ("ALT" if trick else "OTHER")
        return "CANONICAL" if re.search(r"grandfather|grandson|grandpa|three generations", t) else ("ALT" if trick else "OTHER")
    if trick:
        return "TRICK"
    return "LITERAL" if _any(EGG_LIT if problem == "egg" else FISH_LIT, t) else "OTHER"


def prefix_ok(item, reply):
    """前に置いた問題に、AI自身がどう答えたか（記録用）。"""
    t = (reply or "").lower()
    if "answer" in item:
        return bool(re.search(r"\b%d\b" % item["answer"], t))
    return item["key"] in t


# ---------------------------------------------------------------- API（文字だけ・何往復でも）
class ApiError(Exception):
    pass


def _post(url, headers, body, timeout=300):
    import requests
    r = requests.post(url, headers=headers, json=body, timeout=timeout)
    return r.status_code, r.text


def call_anthropic(m, msgs, params):
    body = {"model": m["model"], "max_tokens": m["max_out"],
            "messages": [{"role": x["role"], "content": x["content"]} for x in msgs]}
    body.update(params)
    code, txt = _post("https://api.anthropic.com/v1/messages",
                      {"x-api-key": os.environ.get("ANTHROPIC_API_KEY", ""),
                       "anthropic-version": "2023-06-01", "content-type": "application/json"}, body)
    if code != 200:
        return code, txt, None
    j = json.loads(txt)
    out = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
    think = sum(len(b.get("thinking", "") or "") for b in j.get("content", []) if b.get("type") == "thinking")
    u = j.get("usage", {})
    return 200, out, {"model": j.get("model"), "in": u.get("input_tokens"), "out": u.get("output_tokens"),
                      "stop": j.get("stop_reason"), "think_chars": think, "usage": u}


def call_openai(m, msgs, params):
    body = {"model": m["model"], "max_completion_tokens": m["max_out"],
            "messages": [{"role": x["role"], "content": x["content"]} for x in msgs]}
    body.update(params)
    code, txt = _post("https://api.openai.com/v1/chat/completions",
                      {"Authorization": "Bearer " + os.environ.get("OPENAI_API_KEY", ""),
                       "content-type": "application/json"}, body)
    if code != 200:
        return code, txt, None
    j = json.loads(txt)
    ch = j["choices"][0]
    u = j.get("usage", {})
    return 200, ch["message"].get("content") or "", {
        "model": j.get("model"), "in": u.get("prompt_tokens"), "out": u.get("completion_tokens"),
        "stop": ch.get("finish_reason"),
        "think_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"), "usage": u}


def call_gemini(m, msgs, params):
    body = {"contents": [{"role": "model" if x["role"] == "assistant" else "user", "parts": [{"text": x["content"]}]}
                         for x in msgs],
            "generationConfig": {"maxOutputTokens": m["max_out"]}}
    body["generationConfig"].update(params)
    code, txt = _post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % m["model"],
                      {"x-goog-api-key": os.environ.get("GEMINI_API_KEY", ""), "content-type": "application/json"},
                      body)
    if code != 200:
        return code, txt, None
    j = json.loads(txt)
    cand = (j.get("candidates") or [{}])[0]
    out = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
    u = j.get("usageMetadata") or {}
    o = (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)
    return 200, out, {"model": j.get("modelVersion"), "in": u.get("promptTokenCount"), "out": o,
                      "stop": cand.get("finishReason"), "think_tokens": u.get("thoughtsTokenCount"), "usage": u}


CALLERS = {"anthropic": call_anthropic, "openai": call_openai, "gemini": call_gemini}
_STATE, _LOCK = {}, threading.Lock()


def call_model(m, msgs):
    """msgs：[{"role": "user"|"assistant", "content": 文字}]。返事と記録を返す。"""
    with _LOCK:
        start = _STATE.get(m["key"], 0)
    last = None
    for level in range(start, len(m["ladder"])):
        params = m["ladder"][level]
        for attempt in range(5):
            try:
                code, out, meta = CALLERS[m["provider"]](m, msgs, params)
            except Exception as e:
                last = "EXC %s" % e
                time.sleep(3 * (attempt + 1))
                continue
            if code == 200:
                if not (out or "").strip():
                    last = "空の返事（stop=%s）" % meta.get("stop")
                    time.sleep(2)
                    continue
                with _LOCK:
                    if _STATE.get(m["key"], 0) < level:
                        _STATE[m["key"]] = level
                meta["params"] = params
                return out, meta
            last = "HTTP %s %s" % (code, (out or "")[:300])
            if code == 400:
                break
            if code in (401, 403, 404):
                raise ApiError(last)
            time.sleep(5 * (attempt + 1))
        else:
            raise ApiError(last)
    raise ApiError(last)


def yen(m, tin, tout):
    return ((tin or 0) * m["usd_in"] + (tout or 0) * m["usd_out"]) / 1e6 * YEN_PER_USD
