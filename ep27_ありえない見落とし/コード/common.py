# -*- coding: utf-8 -*-
"""㉗ ありえない見落とし：共通の部品（画像の取得・APIの呼び出し・回答の読み取り）。

論文（Gairola ほか 2026「Stranger Things」arXiv:2611.34881）の試験画像 STRANGE-Bench を、
いまの軽量級のチャットAIに見せて、写っている物を書き出させる。
聞き方は、論文が LLaVA-OneVision に使った2段の指示（付録 B.1.4）の文面そのまま。
論文の実験の再現ではない（論文は GPT・Gemini・Claude を測っていない。人が見た200枚は初期版で、どれかは公開されていない）。
"""
import base64, csv, hashlib, io, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
YEN_PER_USD = 160
HF = "https://huggingface.co/datasets/sidgairo18/strange-bench"
# 画像は約1.4MB×610枚。OneDrive の同期に乗せないよう、実験フォルダの外に置く
CACHE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(HERE, "_cache"), "ai-jikken", "ep27")
IMG_DIR = os.path.join(CACHE, "images")
MANIFEST = os.path.join(CACHE, "tier_manifest.csv")
PROBLEMS = os.path.join(HERE, "problems.json")

# 区分：①対象だけ ②ふつうの相手2つ ③珍しい相手2つ ④一度も一緒に写っていない相手（2つの場面だけ）
TIERS = ["tier1_natural_bg", "tier3_2typical", "tier3_2atypical", "tier_never"]
TIER_JA = {"tier1_natural_bg": "①対象だけ", "tier3_2typical": "②ふつうの相手2つ",
           "tier3_2atypical": "③珍しい相手2つ", "tier_never": "④一度も無い相手2つ"}
PER_ANCHOR = 2
SEED = "ep27|"
# 選んだ610枚の一覧（scene_id,tier,anchor,partners, を改行でつないだ文字列）の SHA-1。
# 2026-11-29 に Hugging Face の tier_manifest.csv から、下の select() と同じ決まりで作った値
EXPECT_SHA1 = "54266621d880719854e0931b927b43a7b05d2d64"
EXPECT_N = 610

MODELS = [
    {"key": "haiku55", "provider": "anthropic", "model": "claude-haiku-5-5", "max_out": 2000,
     "usd_in": 0.10, "usd_out": 0.50, "ladder": [{}], "workers": 4},
    {"key": "gpt6luna", "provider": "openai", "model": "gpt-6-luna", "max_out": 2000,
     "usd_in": 0.10, "usd_out": 0.50, "ladder": [{"reasoning_effort": "low"}, {}], "workers": 4},
    {"key": "gemini35fl", "provider": "gemini", "model": "gemini-3.5-flash-lite", "max_out": 2000,
     "usd_in": 0.30, "usd_out": 2.50, "ladder": [{}], "workers": 4},
]
MODEL_BY_KEY = {m["key"]: m for m in MODELS}

# 論文 付録 B.1.4 の文面そのまま
PROMPTS = {
    1: ("List the object categories that are actually visible in the image. Return ONLY a JSON array of at most "
        "12 UNIQUE short nouns (1–2 words). If you are unsure, omit the object. No explanations. No extra text."),
    2: ("List ONLY small objects that are CLEARLY visible (utensils / containers / handheld items). Return ONLY a "
        "JSON array of at most 8 UNIQUE short nouns (1–2 words). If you are not 100% sure an object is present, "
        "DO NOT include it. Do NOT guess utensils. No explanations. No extra text."),
}

COCO80 = ["person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light",
          "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
          "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
          "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove", "skateboard", "surfboard",
          "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
          "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
          "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard",
          "cell phone", "microwave", "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors",
          "teddy bear", "hair drier", "toothbrush"]
COCO_SET = set(COCO80)

# 言い換えの表（論文の表は公開されていないので自前。論文の例は sofa→couch、mobile phone→cell phone）
ALIAS = {
    "people": "person", "man": "person", "woman": "person", "boy": "person", "girl": "person", "child": "person",
    "kid": "person", "human": "person", "men": "person", "women": "person", "children": "person", "baby": "person",
    "skier": "person", "surfer": "person", "snowboarder": "person", "skateboarder": "person", "player": "person",
    # 下見（2026-11-29）のあとで足した：suv（下見の回答に出た）と、同じ仲間の車の呼び名
    "suv": "car", "van": "car", "minivan": "car", "sedan": "car", "taxi": "car", "jeep": "car",
    "bike": "bicycle", "motorbike": "motorcycle", "scooter": "motorcycle",
    "plane": "airplane", "aeroplane": "airplane", "jet": "airplane", "airliner": "airplane", "aircraft": "airplane",
    "lorry": "truck", "pickup": "truck", "ship": "boat", "sailboat": "boat", "canoe": "boat", "kayak": "boat",
    "rowboat": "boat", "locomotive": "train",
    "stoplight": "traffic light", "traffic signal": "traffic light", "traffic lights": "traffic light",
    "hydrant": "fire hydrant", "meter": "parking meter", "parking meters": "parking meter",
    "kitten": "cat", "puppy": "dog", "pony": "horse", "lamb": "sheep", "bull": "cow", "cattle": "cow", "calf": "cow",
    "ox": "cow", "polar bear": "bear", "grizzly": "bear",
    "rucksack": "backpack", "purse": "handbag", "tote bag": "handbag", "hand bag": "handbag", "necktie": "tie",
    "luggage": "suitcase", "ski": "skis", "ball": "sports ball", "soccer ball": "sports ball",
    "tennis ball": "sports ball", "baseball": "sports ball", "basketball": "sports ball", "football": "sports ball",
    "volleyball": "sports ball", "bat": "baseball bat", "glove": "baseball glove", "mitt": "baseball glove",
    "baseball mitt": "baseball glove", "racket": "tennis racket", "racquet": "tennis racket",
    "tennis racquet": "tennis racket",
    "wineglass": "wine glass", "goblet": "wine glass", "mug": "cup", "coffee cup": "cup", "teacup": "cup",
    "hotdog": "hot dog", "doughnut": "donut", "pizza slice": "pizza", "cake slice": "cake",
    "sofa": "couch", "plant": "potted plant", "houseplant": "potted plant", "flower pot": "potted plant",
    "table": "dining table", "toilet bowl": "toilet", "toilet seat": "toilet",
    "television": "tv", "monitor": "tv", "tv monitor": "tv", "tv set": "tv", "notebook computer": "laptop",
    "laptop computer": "laptop", "computer mouse": "mouse", "remote control": "remote", "tv remote": "remote",
    "mobile phone": "cell phone", "cellphone": "cell phone", "phone": "cell phone", "smartphone": "cell phone",
    "iphone": "cell phone", "mobile": "cell phone", "microwave oven": "microwave", "stove": "oven",
    "fridge": "refrigerator", "books": "book", "wall clock": "clock", "alarm clock": "clock", "flower vase": "vase",
    "pair of scissors": "scissors", "scissor": "scissors", "teddy": "teddy bear", "stuffed bear": "teddy bear",
    "stuffed animal": "teddy bear", "plush bear": "teddy bear", "hair dryer": "hair drier",
    "hairdryer": "hair drier", "blow dryer": "hair drier", "hairdrier": "hair drier", "dryer": "hair drier",
    "tooth brush": "toothbrush", "frisbees": "frisbee", "disc": "frisbee", "flying disc": "frisbee",
    "skate board": "skateboard", "surf board": "surfboard", "snow board": "snowboard", "knives": "knife",
    "sandwiches": "sandwich", "loaves": "sandwich", "oranges": "orange",
}


def _singulars(w):
    """単数形の候補（horses → horse、buses → bus、cherries → cherry）。"""
    out = []
    if w.endswith("ies") and len(w) > 4:
        out.append(w[:-3] + "y")
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        out.append(w[:-1])
    if w.endswith("es") and len(w) > 4:
        out.append(w[:-2])
    return out


def to_coco(phrase):
    """書かれた言葉 → COCO の80種類の名前（当てはまらなければ None）。
    順番：そのまま → 言い換えの表 → 単数形 → 最後の1語（例：wooden bench → bench）。"""
    p = re.sub(r"[^a-z0-9 ]+", " ", (phrase or "").lower().replace("-", " ").replace("_", " "))
    p = re.sub(r"\s+", " ", p).strip()
    if not p:
        return None
    words = p.split(" ")
    cands = [p] + _singulars(p)
    if len(words) > 1:
        two = " ".join(words[-2:])
        cands += [two] + _singulars(two) + [words[-1]] + _singulars(words[-1])
    for c in cands:
        if c in COCO_SET:
            return c
        if c in ALIAS:
            return ALIAS[c]
    return None


def parse_list(text):
    """返事から名前の一覧を取り出す。JSON の配列 → 引用符の中身 → 読点区切り、の順に試す。"""
    text = text or ""
    out = []
    for m in re.finditer(r"\[[^\[\]]*\]", text, re.S):
        try:
            arr = json.loads(m.group(0))
            out += [str(x) for x in arr if isinstance(x, (str, int, float))]
        except Exception:
            out += re.findall(r"[\"']([^\"']+)[\"']", m.group(0))
    if not out:
        out = re.findall(r"\"([^\"]+)\"", text)
    if not out:
        out = [s for s in re.split(r"[,\n;]+", re.sub(r"[\[\]`]", " ", text)) if s.strip()]
    seen, res = set(), []
    for s in out:
        s = s.strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            res.append(s)
    return res


# ---------------------------------------------------------------- 画像の選び方
def select(manifest_text):
    """tier_manifest.csv の中身 → 選んだ場面の一覧。
    決まり：公開版（in_balanced=1）の4区分。④は相手が2つの場面だけ（②③と物の数をそろえる）。
    区分ごと・対象の物ごとに、sha1('ep27|'+scene_id) の小さい順に2枚まで。乱数は使わない。"""
    rows = list(csv.DictReader(io.StringIO(manifest_text)))
    sel = []
    for t in TIERS:
        rs = [r for r in rows if r["tier"] == t and r["in_balanced"] == "1"]
        if t == "tier_never":
            rs = [r for r in rs if r["k"] == "3"]
        by = {}
        for r in rs:
            by.setdefault(r["anchor"], []).append(r)
        for a in sorted(by):
            xs = sorted(by[a], key=lambda r: hashlib.sha1((SEED + r["scene_id"]).encode()).hexdigest())
            for r in xs[:PER_ANCHOR]:
                sel.append({"scene_id": r["scene_id"], "tier": t, "anchor": a,
                            "partners": [p for p in r["partners"].split("|") if p],
                            "strict": r.get("is_strict_clique") or ""})
    return sel


def selection_sha1(sel):
    lines = [",".join([s["scene_id"], s["tier"], s["anchor"], "|".join(s["partners"]), s["strict"]]) for s in sel]
    return hashlib.sha1("\n".join(lines).encode()).hexdigest()


def load_problems():
    return json.load(open(PROBLEMS, encoding="utf-8"))


def pilot_subset(probs):
    """下見：4区分すべてにある対象の物を、名前順に3つ。各区分1枚ずつ＝12枚。"""
    have = {}
    for s in probs:
        have.setdefault(s["anchor"], set()).add(s["tier"])
    anchors = sorted(a for a, ts in have.items() if len(ts) == len(TIERS))[:3]
    out, seen = [], set()
    for s in probs:
        if s["anchor"] in anchors and (s["anchor"], s["tier"]) not in seen:
            seen.add((s["anchor"], s["tier"]))
            out.append(s)
    return out


def image_url(s):
    return "%s/resolve/main/balanced/%s/images/%s.png" % (HF, s["tier"], s["scene_id"])


def image_path(s):
    return os.path.join(IMG_DIR, s["scene_id"] + ".png")


def ensure_image(s):
    import requests
    p = image_path(s)
    if os.path.exists(p) and os.path.getsize(p) > 10000:
        return p
    os.makedirs(IMG_DIR, exist_ok=True)
    last = None
    for attempt in range(4):
        try:
            r = requests.get(image_url(s), timeout=120)
            if r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n":
                tmp = p + ".part%d" % threading.get_ident()
                with open(tmp, "wb") as f:
                    f.write(r.content)
                os.replace(tmp, p)
                return p
            last = "HTTP %s（%d バイト）" % (r.status_code, len(r.content))
        except Exception as e:
            last = "EXC %s" % e
        time.sleep(3 * (attempt + 1))
    raise IOError("画像を取れなかった：%s %s" % (s["scene_id"], last))


def b64(path):
    return base64.b64encode(open(path, "rb").read()).decode()


# ---------------------------------------------------------------- API
class ApiError(Exception):
    pass


def _post(url, headers, body, timeout=300):
    import requests
    r = requests.post(url, headers=headers, json=body, timeout=timeout)
    return r.status_code, r.text


def call_anthropic(m, prompt, img, params):
    body = {"model": m["model"], "max_tokens": m["max_out"], "messages": [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img}},
        {"type": "text", "text": prompt}]}]}
    body.update(params)
    code, txt = _post("https://api.anthropic.com/v1/messages",
                      {"x-api-key": os.environ.get("ANTHROPIC_API_KEY", ""),
                       "anthropic-version": "2023-06-01", "content-type": "application/json"}, body)
    if code != 200:
        return code, txt, None
    j = json.loads(txt)
    out = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
    u = j.get("usage", {})
    return 200, out, {"model": j.get("model"), "in": u.get("input_tokens"), "out": u.get("output_tokens"),
                      "stop": j.get("stop_reason")}


def call_openai(m, prompt, img, params):
    body = {"model": m["model"], "max_completion_tokens": m["max_out"], "messages": [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]}]}
    body.update(params)
    code, txt = _post("https://api.openai.com/v1/chat/completions",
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


def call_gemini(m, prompt, img, params):
    body = {"contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": "image/png", "data": img}},
                                                     {"text": prompt}]}],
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
                      "stop": cand.get("finishReason")}


CALLERS = {"anthropic": call_anthropic, "openai": call_openai, "gemini": call_gemini}
_STATE, _LOCK = {}, threading.Lock()


def call_model(m, prompt, img):
    with _LOCK:
        start = _STATE.get(m["key"], 0)
    last = None
    for level in range(start, len(m["ladder"])):
        params = m["ladder"][level]
        for attempt in range(5):
            try:
                code, out, meta = CALLERS[m["provider"]](m, prompt, img, params)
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
