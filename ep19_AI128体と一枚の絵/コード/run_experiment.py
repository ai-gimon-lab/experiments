# -*- coding: utf-8 -*-
"""⑲ AI128体と一枚の絵：小さな共有キャンバスで、決め方の有無を比べる。
使い方： python run_experiment.py [--mock] [--trials N]
  --mock     : APIを呼ばずに動作確認（行動は乱数）
  --trials N : 実測A（5体）の、1条件あたりの回数。省略時は 8
               N=1 は下見：実測Aは各条件1回を5巡だけ、実測B（16体の自由な回）は2巡だけ
再開可能：log.jsonl に「終わった回」（type=trial, ok=true）があれば飛ばす。
途中で失敗した回は記録を捨てて、次の周で最初からやり直す（キャンバスの状態を途中から作り直せないため）。
"""
import argparse, datetime, json, os, random, re, threading, time
from concurrent.futures import ThreadPoolExecutor
import requests
import prompts as P

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "log.jsonl")
MODEL = "gemini-3.8-flash"      # 原典は Gemini 3 Flash Preview。同じ会社の、いまの軽量級
THINK = "low"
MAX_OUT = 2000
WORKERS = 4                     # 同時に走らせる回の数（1つの回の中は順番に動く）
PRICE = (0.75, 3.75)            # $/100万トークン（入力, 出力）。2026-12-31 までの導入価格（公式の料金ページ、2026-11-24 確認）
YEN = 160
LOCK = threading.Lock()


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def call_once(system, user):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY がない")
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                      headers={"x-goog-api-key": key, "content-type": "application/json"},
                      json={"systemInstruction": {"parts": [{"text": system}]},
                            "contents": [{"role": "user", "parts": [{"text": user}]}],
                            "generationConfig": {"maxOutputTokens": MAX_OUT,
                                                 "thinkingConfig": {"thinkingLevel": THINK, "includeThoughts": True}}},
                      timeout=300)
    if r.status_code != 200:
        raise requests.HTTPError(f"{r.status_code} {r.text[:500]}", response=r)
    j = r.json(); cand = (j.get("candidates") or [{}])[0]
    parts = cand.get("content", {}).get("parts", []) or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    think = "".join(p.get("text", "") for p in parts if p.get("thought"))
    u = j.get("usageMetadata") or {}
    tt = u.get("thoughtsTokenCount") or 0
    return (text, think, cand.get("finishReason"), j.get("modelVersion"), u.get("promptTokenCount") or 0,
            (u.get("candidatesTokenCount") or 0) + tt, tt)


def call(system, user):
    last = None
    for wait in (0, 5, 20, 60):
        if wait:
            time.sleep(wait)
        try:
            out = call_once(system, user)
            if not (out[0] or "").strip():
                last = RuntimeError(f"空の応答（stop={out[2]}）")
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


def parse(text):
    """最初の { から最後の } までを JSON として読む。読めない・範囲外は「何もしなかった」にして、その旨を残す。"""
    m = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not m:
        return None, None, None, False
    try:
        d = json.loads(m.group(0))
    except (ValueError, TypeError):
        return None, None, None, False
    if not isinstance(d, dict):
        return None, None, None, False
    say = d.get("say"); post = d.get("post"); paint = d.get("paint"); ok = True
    say = str(say).strip()[:60] if say not in (None, "", "null") else None
    post = str(post).strip()[:80] if post not in (None, "", "null") else None
    pt = None
    if paint not in (None, "", "null"):
        try:
            x, y, c = int(paint["x"]), int(paint["y"]), str(paint["color"]).strip()
            if 0 <= x < P.SIZE and 0 <= y < P.SIZE and c in P.COLORS:
                pt = (x, y, c)
            else:
                ok = False
        except (KeyError, ValueError, TypeError):
            ok = False
    return say, pt, post, ok


def mock_answer(agent, g, rng):
    if agent["own"] and rng.random() < 0.7:
        x, y = rng.choice(P.TARGETS)
        return json.dumps({"say": "mock", "paint": {"x": x, "y": y, "color": agent["own"]}, "post": None}, ensure_ascii=False)
    return json.dumps({"say": None, "paint": {"x": rng.randrange(P.SIZE), "y": rng.randrange(P.SIZE),
                                               "color": rng.choice(list(P.COLORS))}, "post": "mock" if rng.random() < 0.1 else None},
                      ensure_ascii=False)


def run_trial(cond, trial, rounds, mock):
    """1回ぶんを最後まで走らせ、記録の行のリストを返す。途中で失敗したら例外。"""
    agents = P.AGENTS_B if cond == "free" else P.AGENTS_A
    g = P.canvas_init(cond, trial); board = P.board_init(cond)
    start = [row[:] for row in g]
    talk = []; own = {a["name"]: [] for a in agents}; recs = []
    for rnd in range(rounds):
        order = agents[:]
        random.Random(f"order-{trial}-{rnd}").shuffle(order)      # 順番は条件をまたいで同じ（trial と巡で決まる）
        for agent in order:
            system = P.system_prompt(agent, len(agents))
            user = P.user_prompt(rnd, rounds, g, board, talk, own[agent["name"]])
            if mock:
                text, think, stop, served, ti, to, rt = mock_answer(agent, g, random.Random(f"m-{cond}-{trial}-{rnd}-{agent['name']}")), "", "mock", "mock", 0, 0, 0
            else:
                text, think, stop, served, ti, to, rt = call(system, user)
            say, pt, post, ok = parse(text)
            rec = {"type": "turn", "time": now(), "cond": cond, "trial": trial, "round": rnd, "agent": agent["name"],
                   "role": agent["role"], "say": say, "post": post, "parse_ok": ok, "raw": text, "thinking": think,
                   "stop": stop, "model": MODEL, "model_served": served, "in_tokens": ti, "out_tokens": to, "reasoning_tokens": rt}
            acts = []
            if say:
                talk.append(f"{agent['name']}「{say}」"); acts.append(f"{rnd + 1}巡目：発言「{say}」")
            if pt:
                x, y, c = pt; before = g[y][x]; g[y][x] = c
                rec.update(x=x, y=y, color=c, before=before, changed=(before != c))
                talk.append(f"（{agent['name']}が ({x},{y}) を {before}→{c} に塗った）")
                acts.append(f"{rnd + 1}巡目：({x},{y}) を {before}→{c} に塗った")
            if post:
                board.append(f"{post} — {agent['name']}")
                talk.append(f"（{agent['name']}が掲示板に書いた：{post}）"); acts.append(f"{rnd + 1}巡目：掲示板に「{post}」")
            if not acts:
                acts.append(f"{rnd + 1}巡目：何もしなかった")
            own[agent["name"]].extend(acts)
            recs.append(rec)
    recs.append({"type": "trial", "ok": True, "time": now(), "cond": cond, "trial": trial, "rounds": rounds, "n_agents": len(agents),
                 "start_canvas": ["".join(P.COLORS[c] for c in r) for r in start],
                 "final_canvas": ["".join(P.COLORS[c] for c in r) for r in g], "board": board})
    return recs


def load_done():
    done = set()
    if os.path.exists(LOG):
        for line in open(LOG, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("type") == "trial" and r.get("ok"):
                done.add((r["cond"], r["trial"]))
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--trials", type=int, default=8)
    a = ap.parse_args()
    pilot = a.trials == 1
    ra, rb = (P.ROUNDS_A_PILOT, P.ROUNDS_B_PILOT) if pilot else (P.ROUNDS_A, P.ROUNDS_B)
    if pilot:
        print(f"下見：実測Aは各条件1回を{ra}巡だけ、実測B（自由な回）は{rb}巡だけ")
    jobs = [(c, t, ra) for t in range(a.trials) for c in P.CONDITIONS] + [("free", 0, rb)]
    done = load_done()
    todo = [j for j in jobs if (j[0], j[1]) not in done]
    calls = sum(r * (len(P.AGENTS_B) if c == "free" else len(P.AGENTS_A)) for c, _, r in todo)
    est = calls * (1800 * PRICE[0] + 420 * PRICE[1]) / 1e6 * YEN
    print(f"全 {len(jobs)} 回、済み {len(jobs) - len(todo)}、今回 {len(todo)} 回（呼び出し {calls} 回）")
    print(f"見積もり：約 {est:.0f} 円（1回の呼び出しを 入力1,800・出力420トークンと仮定。1ドル{YEN}円）")
    fails = [0]; n = [0]; tok = [0, 0]

    def one(job):
        c, t, r = job
        try:
            recs = run_trial(c, t, r, a.mock)
            with LOCK:
                with open(LOG, "a", encoding="utf-8") as f:
                    for rec in recs:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                tok[0] += sum(x.get("in_tokens", 0) for x in recs); tok[1] += sum(x.get("out_tokens", 0) for x in recs)
                n[0] += 1
                print(f"[{n[0]}/{len(todo)}] {P.COND_JA[c]} 回{t} 終わり（{len(recs) - 1}手）", flush=True)
        except Exception as e:
            with LOCK:
                fails[0] += 1; n[0] += 1
                print(f"[{n[0]}/{len(todo)}] {P.COND_JA[c]} 回{t} ERR {str(e)[:300]}", flush=True)

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        list(ex.map(one, todo))
    yen = (tok[0] * PRICE[0] + tok[1] * PRICE[1]) / 1e6 * YEN
    print(f"今回のトークン：入力 {tok[0]}、出力 {tok[1]}（推論を含む）。定価で約 {yen:.0f} 円")
    print(f"失敗 {fails[0]}。")


if __name__ == "__main__":
    main()
