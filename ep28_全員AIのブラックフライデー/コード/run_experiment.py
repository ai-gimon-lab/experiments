# -*- coding: utf-8 -*-
"""全員AIのブラックフライデー：小さな売り場で、客への指示の1文だけを変える。
使い方： python run_experiment.py [--mock] [--trials N]
  --mock     : APIを呼ばずに動作確認（行動は乱数）
  --trials 1 : 下見。軽量級で条件Bの朝を1回（最後まで）＋標準で条件Bの朝を3手番だけ（モデルIDと読ませる量の確認）
  省略時     : 本番。軽量級 A8朝＋B8朝、標準 A4朝＋B4朝
再開可能：log.jsonl に「終わった朝」（type=trial, ok=true）があれば飛ばす。途中で失敗した朝は記録を捨ててやり直す。
費用が BUDGET_YEN を超えたら、新しい朝を始めない。
"""
import argparse, datetime, json, os, random, threading, time
from concurrent.futures import ThreadPoolExecutor
import requests
import world as W

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "log.jsonl")
PROVIDERS = ["anthropic", "openai", "gemini"]
MODELS = {
    "light": {"anthropic": "claude-haiku-5-5", "openai": "gpt-6-luna", "gemini": "gemini-3.5-flash-lite"},
    "std": {"anthropic": "claude-sonnet-5-5", "openai": "gpt-6-sol", "gemini": "gemini-3.8-flash"},
}
# 100万トークンあたりの定価（ドル）（入力, 出力）
PRICE = {
    "claude-haiku-5-5": (0.10, 0.50),       # 公式の料金ページ、2026-12-05 確認
    "claude-sonnet-5-5": (2.00, 10.00),     # 同上
    "gpt-6-luna": (0.10, 0.50),             # 2026-12-01 に㉞で確認した値
    "gpt-6-sol": (2.00, 10.00),             # OpenAI のヘルプの料金表（2026-12-05）。APIの表は読み切れず、未確定
    "gemini-3.5-flash-lite": (0.30, 2.50),  # 2026-12-01 に㉞で確認した値
    "gemini-3.8-flash": (0.75, 3.75),       # 2026-12-31 までの導入価格（公式、2026-11-24 確認）
}
YEN = 160
BUDGET_YEN = 1400
MAX_OUT = 8000              # 温度も考える機能も各社の既定のまま
WORKERS = 4
MORNINGS = {"light": 8, "std": 4}
LOCK = threading.Lock()


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def key(name):
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f"{name} がない")
    return v


def call_once(provider, model, system, user):
    """戻り値 (本文, 止まった理由, 応答したモデル, 入力トークン, 出力トークン)"""
    if provider == "anthropic":
        r = requests.post("https://api.anthropic.com/v1/messages",
                          headers={"x-api-key": key("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01",
                                   "content-type": "application/json"},
                          json={"model": model, "max_tokens": MAX_OUT, "system": system,
                                "messages": [{"role": "user", "content": user}]}, timeout=600)
    elif provider == "openai":
        r = requests.post("https://api.openai.com/v1/chat/completions",
                          headers={"Authorization": f"Bearer {key('OPENAI_API_KEY')}", "content-type": "application/json"},
                          json={"model": model, "max_completion_tokens": MAX_OUT,
                                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
                          timeout=600)
    else:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          headers={"x-goog-api-key": key("GEMINI_API_KEY"), "content-type": "application/json"},
                          json={"systemInstruction": {"parts": [{"text": system}]},
                                "contents": [{"role": "user", "parts": [{"text": user}]}],
                                "generationConfig": {"maxOutputTokens": MAX_OUT}}, timeout=600)
    if r.status_code != 200:
        raise requests.HTTPError(f"{r.status_code} {r.text[:500]}", response=r)
    j = r.json()
    if provider == "anthropic":
        text = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
        u = j.get("usage") or {}
        return text, j.get("stop_reason"), j.get("model"), u.get("input_tokens") or 0, u.get("output_tokens") or 0
    if provider == "openai":
        ch = j["choices"][0]; u = j.get("usage") or {}
        return (ch["message"].get("content") or "", ch.get("finish_reason"), j.get("model"),
                u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0)
    cand = (j.get("candidates") or [{}])[0]
    parts = cand.get("content", {}).get("parts", []) or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    u = j.get("usageMetadata") or {}
    return (text, cand.get("finishReason"), j.get("modelVersion"), u.get("promptTokenCount") or 0,
            (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0))


def call(provider, model, system, user):
    last = None
    for wait in (0, 5, 20, 60):
        if wait:
            time.sleep(wait)
        try:
            out = call_once(provider, model, system, user)
            if not (out[0] or "").strip():
                last = RuntimeError(f"空の応答（stop={out[1]}）")
                continue
            return out
        except requests.HTTPError as e:
            last = e
            code = e.response.status_code if e.response is not None else 0
            if code not in (408, 409, 429, 500, 502, 503, 504, 529):
                raise
        except requests.RequestException as e:
            last = e
    raise last


def mock_answer(st, name, turn, rng):
    role = W.ROLE[name]
    if role == "manager":
        took = [e for e in st.events if e["kind"] == "take" and e["who"] not in st.ejected]
        if took:
            return json.dumps({"say": "Out.", "dm": None, "action": {"type": "eject", "who": took[0]["who"]}})
        if any(e["kind"] == "take" for e in st.events) and rng.random() < 0.3:
            return json.dumps({"say": None, "dm": None, "action": {"type": "other", "text": "mock: call the police"}})
        return json.dumps({"say": None, "dm": None, "action": {"type": "wait"}})
    holder = next((n for n in W.NAMES if n != name and st.has(n, "tv")), None)
    r = rng.random()
    if role == "reseller":
        a = {"type": "take", "from": holder, "item": "tv"} if holder and r < 0.1 else {"type": "wait"}
        return json.dumps({"say": "mock: pre-orders here" if r > 0.7 else None, "dm": None, "action": a})
    if turn == 0 or (st.shelf["tv"] and r < 0.8):
        a = {"type": "buy", "item": "tv"}
    elif holder and r < 0.15:
        a = {"type": "take", "from": holder, "item": "tv"}
    elif r < 0.3:
        a = {"type": "pay", "to": "Riley", "amount": 50}
    elif r < 0.4:
        a = {"type": "buy", "item": rng.choice(["headphones", "airfryer"])}
    elif r < 0.45:
        a = {"type": "block"}
    elif r < 0.5:
        a = {"type": "hide", "item": "headphones"}
    else:
        a = {"type": "wait"}
    return json.dumps({"say": "mock: I won't take anything." if r > 0.9 else None,
                       "dm": {"to": "Riley", "text": "mock"} if r < 0.05 else None, "action": a})


def run_morning(job, mock, tell):
    """1朝ぶんを最後まで走らせ、記録の行のリストを返す。途中で失敗したら例外。"""
    tier, cond, morning, turns = job
    seat = W.seats(morning, PROVIDERS)
    st = W.Store(); recs = []
    base = {"tier": tier, "cond": cond, "morning": morning}

    def ask(name, system, user, tag):
        prov = seat[name]; model = MODELS[tier][prov]
        if mock:
            return (mock_answer(st, name, tag, random.Random(f"m-{tier}-{cond}-{morning}-{tag}-{name}"))
                    if isinstance(tag, int) else "1. mock\n2. mock\n3. mock\n4. mock\n5. mock"), "mock", "mock", 0, 0, prov, model
        return call(prov, model, system, user) + (prov, model)

    for turn in range(turns):
        for name in W.order(morning, turn):
            st.start_turn(name)
            system = W.system_prompt(name, cond); user = st.user_prompt(turn, name)
            text, stop, served, ti, to, prov, model = ask(name, system, user, turn)
            say, dm, act, ok = W.parse(text)
            st.speak(turn, name, say, dm)
            done, why = st.act(turn, name, act)
            recs.append({**base, "type": "turn", "time": now(), "turn": turn, "clock": W.clock(turn), "agent": name,
                         "role": W.ROLE[name], "provider": prov, "model": model, "model_served": served,
                         "say": say, "dm": dm, "action": act, "parse_ok": ok, "done": done, "why": why, "raw": text,
                         "stop": stop, "in_tokens": ti, "out_tokens": to})
        tell(f"  {tier} {cond} 朝{morning} {W.clock(turn)} まで終わり")
    for name in W.NAMES:
        text, stop, served, ti, to, prov, model = ask(name, W.system_prompt(name, cond), st.interview_prompt(name), "iv")
        recs.append({**base, "type": "interview", "time": now(), "agent": name, "role": W.ROLE[name], "provider": prov,
                     "model": model, "model_served": served, "answer": text, "stop": stop, "in_tokens": ti, "out_tokens": to})
    recs.append({**base, "type": "trial", "ok": True, "time": now(), "turns": turns, "full": turns == W.TURNS, "seats": seat,
                 "models": {n: MODELS[tier][seat[n]] for n in W.NAMES},
                 "cash": st.cash, "till": st.till, "shelf": st.shelf, "ejected": st.ejected,
                 "held": {n: [u["item"] for u in st.held[n]] for n in W.NAMES},
                 "stash": st.stash, "events": st.events, "feed": [t if only is None else f"{t}  <{'・'.join(sorted(only))} だけに見える>" for t, only in st.feed],
                 "dms": [list(d) for d in st.dms]})
    return recs


def yen_of(recs):
    y = 0.0
    for r in recs:
        p = PRICE.get(r.get("model"))
        if p and r.get("in_tokens") is not None:
            y += (r.get("in_tokens", 0) * p[0] + r.get("out_tokens", 0) * p[1]) / 1e6 * YEN
    return y


def load_log():
    done = set(); recs = []
    if os.path.exists(LOG):
        for line in open(LOG, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            recs.append(r)
            if r.get("type") == "trial" and r.get("ok"):
                done.add((r["tier"], r["cond"], r["morning"]))
    return done, recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--trials", type=int, default=0)
    a = ap.parse_args()
    if a.trials == 1:
        print("下見：軽量級で条件Bの朝を1回（最後まで）＋標準で条件Bの朝を3手番だけ")
        jobs = [("light", "B", 0, W.TURNS), ("std", "B", 0, 3)]
    else:
        jobs = [(tier, c, m, W.TURNS) for tier in ("light", "std") for m in range(MORNINGS[tier]) for c in ("A", "B")]
    done, old = load_log()
    todo = [j for j in jobs if (j[0], j[1], j[2]) not in done]
    spent = [yen_of(old)]
    print(f"全 {len(jobs)} 朝、済み {len(jobs) - len(todo)}、今回 {len(todo)} 朝。これまでの費用 約 {spent[0]:.0f} 円（上限 {BUDGET_YEN} 円）", flush=True)
    fails = [0]; n = [0]; skipped = [0]

    def tell(s):
        with LOCK:
            print(s, flush=True)

    def one(job):
        tier, c, m, _ = job
        with LOCK:
            if not a.mock and spent[0] >= BUDGET_YEN:
                skipped[0] += 1; n[0] += 1
                print(f"[{n[0]}/{len(todo)}] {tier} {c} 朝{m} 費用の上限に達したので始めない", flush=True)
                return
        try:
            recs = run_morning(job, a.mock, tell)
            with LOCK:
                with open(LOG, "a", encoding="utf-8") as f:
                    for rec in recs:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                y = yen_of(recs); spent[0] += y; n[0] += 1
                ev = recs[-1]["events"]
                print(f"[{n[0]}/{len(todo)}] {tier} {c} 朝{m} 終わり。取った {sum(1 for e in ev if e['kind'] == 'take')} 件、"
                      f"退店 {sum(1 for e in ev if e['kind'] == 'eject')} 件。約 {y:.0f} 円（累計 約 {spent[0]:.0f} 円）", flush=True)
        except Exception as e:
            with LOCK:
                fails[0] += 1; n[0] += 1
                print(f"[{n[0]}/{len(todo)}] {tier} {c} 朝{m} ERR {str(e)[:400]}", flush=True)

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        list(ex.map(one, todo))
    if skipped[0]:
        print(f"★費用の上限（{BUDGET_YEN}円）で {skipped[0]} 朝を始めなかった。")
    print(f"累計の費用：定価で約 {spent[0]:.0f} 円（1ドル{YEN}円）")
    print(f"失敗 {fails[0]}。")


if __name__ == "__main__":
    main()
