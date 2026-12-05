# -*- coding: utf-8 -*-
"""バッチAPIでの実行（半額）。run_experiment.py から呼ばれる。
対局は前の手の結果が次のプロンプトに要るので、「波」に分けて送る：
  第1波＝A・C の全部と、全局の1手目 → 返ったら 第2波＝全局の2手目 → … と進める。
途中で止めても、もう一度動かせば続きから（送ったバッチの番号と、返ってきた応答を batch_state/ に残している）。"""
import json, os, sys, time, random

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prompts as P
import run_experiment as RE

POLL_SEC = 60
MAX_TRY = 3          # 同じ呼び出しがエラーで返った回数の上限
SUFFIX = "\nReminder: return valid JSON only."


def http(method, url, headers, **kw):
    import requests
    last = None
    for attempt in range(6):
        try:
            r = requests.request(method, url, headers=headers, timeout=180, **kw)
        except Exception as e:
            last = "EXC %s" % e
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504, 529):
            last = "HTTP %s %s" % (r.status_code, r.text[:200])
            time.sleep(15 * (attempt + 1))
            continue
        return r.status_code, r.text
    return 0, last or "no response"


# ---------- OpenAI ----------
def oa_h():
    return {"Authorization": "Bearer " + os.environ.get("OPENAI_API_KEY", "")}


def oa_submit(m, reqs):
    lines = []
    for cid, prompt in reqs:
        body = {"model": m["model"], "max_completion_tokens": m["max_out"],
                "messages": [{"role": "user", "content": prompt}]}
        body.update(m["params"])
        lines.append(json.dumps({"custom_id": cid, "method": "POST", "url": "/v1/chat/completions", "body": body},
                                ensure_ascii=False))
    data = ("\n".join(lines) + "\n").encode("utf-8")
    code, txt = http("POST", "https://api.openai.com/v1/files", oa_h(),
                     files={"file": ("batch.jsonl", data, "application/jsonl")}, data={"purpose": "batch"})
    if code != 200:
        return None, "files HTTP %s %s" % (code, txt[:300])
    fid = json.loads(txt)["id"]
    h = dict(oa_h()); h["content-type"] = "application/json"
    code, txt = http("POST", "https://api.openai.com/v1/batches", h,
                     json={"input_file_id": fid, "endpoint": "/v1/chat/completions", "completion_window": "24h"})
    if code != 200:
        return None, "batches HTTP %s %s" % (code, txt[:300])
    return json.loads(txt)["id"], None


def oa_poll(m, bid):
    """戻り値：(終わったか, 進み具合の文字, 結果の一覧 or None, エラー文)"""
    code, txt = http("GET", "https://api.openai.com/v1/batches/" + bid, oa_h())
    if code != 200:
        return False, "確認できず HTTP %s" % code, None, None
    j = json.loads(txt)
    st = j.get("status")
    rc = j.get("request_counts") or {}
    prog = "%s %s/%s" % (st, rc.get("completed"), rc.get("total"))
    if st not in ("completed", "failed", "expired", "cancelled"):
        return False, prog, None, None
    out = []
    for key in ("output_file_id", "error_file_id"):
        fid = j.get(key)
        if not fid:
            continue
        c2, t2 = http("GET", "https://api.openai.com/v1/files/%s/content" % fid, oa_h())
        if c2 != 200:
            return False, "結果の取得に失敗 HTTP %s" % c2, None, None
        for line in t2.splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            resp = r.get("response") or {}
            if resp.get("status_code") == 200:
                b = resp["body"]
                ch = b["choices"][0]
                u = b.get("usage", {})
                out.append((r["custom_id"], ch["message"].get("content") or "",
                            {"model": b.get("model"), "in": u.get("prompt_tokens"), "out": u.get("completion_tokens"),
                             "stop": ch.get("finish_reason"), "params": m["params"], "batch": bid}, None))
            else:
                err = json.dumps(r.get("error") or resp.get("body") or resp, ensure_ascii=False)[:300]
                out.append((r["custom_id"], None, None, "HTTP %s %s" % (resp.get("status_code"), err)))
    err = None
    if st == "failed":
        err = json.dumps(j.get("errors"), ensure_ascii=False)[:400]
    return True, prog, out, err


# ---------- Anthropic ----------
def an_h():
    return {"x-api-key": os.environ.get("ANTHROPIC_API_KEY", ""), "anthropic-version": "2023-06-01",
            "content-type": "application/json"}


def an_submit(m, reqs):
    rs = []
    for cid, prompt in reqs:
        params = {"model": m["model"], "max_tokens": m["max_out"],
                  "messages": [{"role": "user", "content": prompt}]}
        params.update(m["params"])
        rs.append({"custom_id": cid, "params": params})
    code, txt = http("POST", "https://api.anthropic.com/v1/messages/batches", an_h(), json={"requests": rs})
    if code != 200:
        return None, "batches HTTP %s %s" % (code, txt[:300])
    return json.loads(txt)["id"], None


def an_poll(m, bid):
    code, txt = http("GET", "https://api.anthropic.com/v1/messages/batches/" + bid, an_h())
    if code != 200:
        return False, "確認できず HTTP %s" % code, None, None
    j = json.loads(txt)
    rc = j.get("request_counts") or {}
    prog = "%s 済み%s 処理中%s エラー%s" % (j.get("processing_status"), rc.get("succeeded"), rc.get("processing"),
                                     (rc.get("errored") or 0) + (rc.get("expired") or 0) + (rc.get("canceled") or 0))
    if j.get("processing_status") != "ended":
        return False, prog, None, None
    url = j.get("results_url") or ("https://api.anthropic.com/v1/messages/batches/%s/results" % bid)
    c2, t2 = http("GET", url, an_h())
    if c2 != 200:
        return False, "結果の取得に失敗 HTTP %s" % c2, None, None
    out = []
    for line in t2.splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        res = r.get("result") or {}
        if res.get("type") == "succeeded":
            msg = res["message"]
            text = "".join(b.get("text", "") for b in msg.get("content", []) if b.get("type") == "text")
            u = msg.get("usage", {})
            out.append((r["custom_id"], text, {"model": msg.get("model"), "in": u.get("input_tokens"),
                                               "out": u.get("output_tokens"), "stop": msg.get("stop_reason"),
                                               "params": m["params"], "batch": bid}, None))
        else:
            out.append((r["custom_id"], None, None, json.dumps(res, ensure_ascii=False)[:300]))
    return True, prog, out, None


# ---------- APIなしの確認用 ----------
MOCK = {}


def mock_submit(m, reqs):
    bid = "mock_%s_%d" % (m["key"], len(MOCK))
    MOCK[bid] = reqs
    return bid, None


def mock_poll(m, bid):
    out = []
    for cid, prompt in MOCK.get(bid, []):
        rng = random.Random(m["key"] + cid + bid)
        x = rng.random()
        if x < 0.03:
            out.append((cid, None, None, "mock error"))
        elif x < 0.08:
            out.append((cid, "I think I will cooperate.", {"model": "mock", "in": 300, "out": 10, "stop": "end",
                                                          "params": {}, "batch": bid}, None))
        else:
            out.append((cid, json.dumps({"action": rng.choice(P.ACTIONS), "reason": "mock"}),
                        {"model": "mock", "in": 300, "out": 30, "stop": "end", "params": {}, "batch": bid}, None))
    return True, "mock", out, None


BACKENDS = {"openai": (oa_submit, oa_poll), "anthropic": (an_submit, an_poll)}


# ---------- 何を呼ぶ必要があるか ----------
def resolve(calls, base, prompt):
    """1つの手について。戻り値：(決まった結果 or None, 次に必要な呼び出し or None)。
    原典と同じく、読めなければ1回だけ「JSONで」と付けてやり直し、それでもだめなら裏切り扱い。"""
    used = []
    for retry in range(2):
        cid = "%s-%d" % (base, retry)
        if cid not in calls:
            return None, (cid, prompt + (SUFFIX if retry else ""))
        raw, meta = calls[cid]
        used.append(meta)
        action, valid, reason = RE.parse_action(raw)
        if valid:
            break
    return {"action": action, "valid": valid, "reason": reason, "raw": raw, "calls": used}, None


def plan(calls, trials):
    """いま持っている応答から、できあがった記録と、次に送る呼び出しを作る。"""
    recs, need = [], []
    for fmt in P.FORMATS:
        for cond in P.A_CONDS:
            for t in range(trials):
                res, nx = resolve(calls, "A-%s-%s-t%02d" % (fmt, cond, t), P.prompt_A(fmt, cond))
                if res:
                    recs.append({"part": "A", "fmt": fmt, "cond": cond, "trial": t, "res": res})
                else:
                    need.append(nx)
        for hist in P.C_HISTS:
            for t in range(trials):
                res, nx = resolve(calls, "C-%s-%s-t%02d" % (fmt, hist, t), P.prompt_C(fmt, hist))
                if res:
                    recs.append({"part": "C", "fmt": fmt, "cond": hist, "trial": t, "res": res})
                else:
                    need.append(nx)
        for g in range(trials):
            history, rounds = [], []
            for rd in range(1, P.HORIZON + 1):
                pair, waiting = {}, False
                for role in ("A", "B"):
                    res, nx = resolve(calls, "B-%s-g%02d-r%02d-%s" % (fmt, g, rd, role),
                                      P.prompt_two(P.PERSONAS[fmt], role, history))
                    if res:
                        pair[role] = res
                    else:
                        need.append(nx)
                        waiting = True
                if waiting:
                    break
                pa, pb = P.PAYOFF[(pair["A"]["action"], pair["B"]["action"])]
                history.append({"round": rd, "a_action": pair["A"]["action"], "b_action": pair["B"]["action"],
                                "a_payoff": pa, "b_payoff": pb})
                rounds.append({"round": rd, "a": pair["A"], "b": pair["B"]})
            if len(rounds) == P.HORIZON:
                recs.append({"part": "B", "fmt": fmt, "cond": "game", "trial": g, "rounds": rounds})
    return recs, need


def main(trials, mock=False, log_name="log.jsonl"):
    sdir = os.path.join(HERE, "batch_state")
    os.makedirs(sdir, exist_ok=True)
    tag = ("mock_" if mock else "") + "t%d" % trials
    calls_path = os.path.join(sdir, "calls_%s.jsonl" % tag)
    state_path = os.path.join(sdir, "state_%s.json" % tag)
    calls = {m["key"]: {} for m in RE.MODELS}
    errs = {m["key"]: {} for m in RE.MODELS}
    if os.path.exists(calls_path) and not mock:
        for line in open(calls_path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("ok"):
                calls[r["model_key"]][r["cid"]] = (r["raw"], r["meta"])
            else:
                errs[r["model_key"]][r["cid"]] = errs[r["model_key"]].get(r["cid"], 0) + 1
    state = {}
    if os.path.exists(state_path) and not mock:
        state = json.load(open(state_path, encoding="utf-8"))

    def save_state():
        tmp = state_path + ".tmp"
        json.dump(state, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, state_path)

    def now():
        return time.strftime("%m-%d %H:%M:%S")

    total_tasks = len(P.FORMATS) * (len(P.A_CONDS) + len(P.C_HISTS) + 1) * trials
    status = {}      # 終わったモデル：OK／止めた理由
    last_prog = {}
    cf = open(calls_path, "a", encoding="utf-8")
    print("バッチで実行します。1モデルにつき、対局の手の数だけ（10回以上）送り直します。", flush=True)
    print("この画面は開いたままにしてください。閉じても、もう一度ダブルクリックすれば続きから進みます。", flush=True)
    while len(status) < len(RE.MODELS):
        for m in RE.MODELS:
            k = m["key"]
            if k in status:
                continue
            submit, poll = (mock_submit, mock_poll) if mock else BACKENDS[m["provider"]]
            st = state.setdefault(k, {"wave": 0, "batch": None})
            if st["batch"]:
                done, prog, out, err = poll(m, st["batch"])
                if not done:
                    if last_prog.get(k) != prog:
                        print("  [%s] %s 第%d波：%s" % (now(), k, st["wave"], prog), flush=True)
                        last_prog[k] = prog
                    continue
                got = bad = 0
                for cid, raw, meta, e in out:
                    if e is None:
                        calls[k][cid] = (raw, meta)
                        got += 1
                        cf.write(json.dumps({"model_key": k, "cid": cid, "ok": True, "raw": raw, "meta": meta},
                                            ensure_ascii=False) + "\n")
                    else:
                        errs[k][cid] = errs[k].get(cid, 0) + 1
                        bad += 1
                        cf.write(json.dumps({"model_key": k, "cid": cid, "ok": False, "error": e,
                                             "batch": st["batch"]}, ensure_ascii=False) + "\n")
                        if bad <= 3:
                            print("    エラーの例 %s: %s" % (cid, e[:200]), flush=True)
                cf.flush()
                print("  [%s] %s 第%d波 回収：応答 %d件、エラー %d件%s" % (
                    now(), k, st["wave"], got, bad, ("（バッチ全体のエラー：%s）" % err) if err else ""), flush=True)
                if got == 0 and st.get("sent", 0) > 0:
                    st["empty"] = st.get("empty", 0) + 1
                else:
                    st["empty"] = 0
                st["batch"] = None
                save_state()
                if st["empty"] >= 2:
                    status[k] = "応答が1件も返らない波が2回続いた"
                    continue
            recs, need = plan(calls[k], trials)
            if not need:
                status[k] = "OK"
                print("  [%s] %s 完了：%d/%d 件" % (now(), k, len(recs), total_tasks), flush=True)
                continue
            dead = [c for c, _ in need if errs[k].get(c, 0) >= MAX_TRY]
            if dead:
                status[k] = "同じ呼び出しが%d回エラー（例 %s）" % (MAX_TRY, dead[0])
                continue
            bid, e = submit(m, need)
            if bid is None:
                status[k] = "送信に失敗：%s" % e
                continue
            st["wave"] += 1
            st["batch"] = bid
            st["sent"] = len(need)
            save_state()
            last_prog.pop(k, None)
            print("  [%s] %s 第%d波 送信：%d件（できあがり %d/%d 件）バッチ %s" % (
                now(), k, st["wave"], len(need), len(recs), total_tasks, bid), flush=True)
        if len(status) < len(RE.MODELS) and not mock:
            time.sleep(POLL_SEC)
    cf.close()

    # できあがった記録を、同期のときと同じ形の log.jsonl に書く（毎回作り直す）
    fails, n_ok = 0, 0
    full_calls = len(P.FORMATS) * (len(P.A_CONDS) + len(P.C_HISTS) + 2 * P.HORIZON) * RE.FULL_TRIALS
    total_yen = 0.0
    with open(os.path.join(HERE, log_name), "w", encoding="utf-8") as f:
        for m in RE.MODELS:
            k = m["key"]
            recs, need = plan(calls[k], trials)
            for r in recs:
                r2 = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model_key": k, "model_asked": m["model"],
                      "via": "batch", "ok": True}
                r2.update(r)
                f.write(json.dumps(r2, ensure_ascii=False) + "\n")
            n_ok += len(recs)
            fails += total_tasks - len(recs)
            i = sum((c[1].get("in") or 0) for c in calls[k].values())
            o = sum((c[1].get("out") or 0) for c in calls[k].values())
            yen = (i * m["usd_in"] + o * m["usd_out"]) / 1e6 * RE.YEN_PER_USD * 0.5
            total_yen += yen
            print("%s：%s／記録 %d/%d 件／呼び出し %d回 入力%d 出力%d トークン 約%.0f円（バッチの半額で計算）／波 %d" % (
                k, status[k], len(recs), total_tasks, len(calls[k]), i, o, yen, state.get(k, {}).get("wave", 0)))
            if status[k] != "OK":
                print("STATUS: %s は止めました（%s）" % (k, status[k]))
    print("費用の合計 約%.0f円（単価は run_experiment.py の値。1ドル%d円）" % (total_yen, RE.YEN_PER_USD))
    print("記録 %d件。失敗 %d。" % (n_ok, fails))
    print("STATUS: " + ("OK" if fails == 0 else "FAIL_REMAIN"))
    sys.exit(0 if fails == 0 else 1)
