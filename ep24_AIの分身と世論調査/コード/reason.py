# -*- coding: utf-8 -*-
"""追加の実験（本番とは別）：理由を言わせる。60人（同じ人に10回聞いた60人）× 3モデル ＝ 180回・同期
本番（log.jsonl）は番号1文字だけを答えさせたので、理由が残っていない。ここでは番号と理由を一言で答えさせる。
理由を言わせると答えが変わることがあるので、本番の数字とは混ぜない。記録は reason_log.jsonl。

  python reason.py --mock   APIを使わない動作確認
  python reason.py          本物のAPI
"""
import argparse, json, os, re, sys, time, unicodedata
import common as cm
import prompts as pr

LOG = os.path.join(cm.HERE, "reason_log.jsonl")
TAIL_OLD = "〔選んだ選択肢の番号だけを、半角数字1文字で答えてください。何も答えないことを選ぶ場合は 0 と答えてください。ほかの文字は書かないでください。〕"
TAIL_NEW = ("〔1行目に、選んだ選択肢の番号だけを半角数字1文字で書いてください（何も答えないことを選ぶ場合は 0）。"
            "2行目に、そう答えた理由を、この人物自身の言葉で一言（40字以内）で書いてください。ほかの文字は書かないでください。〕")


def build(p):
    t = pr.build_answer(p)
    assert TAIL_OLD in t
    return t.replace(TAIL_OLD, TAIL_NEW)


def split(text):
    t = unicodedata.normalize("NFKC", text or "").replace("*", "").replace("`", "").strip()
    lines = [l.strip() for l in t.split("\n") if l.strip()]
    if not lines:
        return None, ""
    m = re.match(r"^[\s\"'「(（\[]*([0-4])(?![0-9])", lines[0])
    if not m:
        return None, t
    rest = lines[0][m.end():].strip(" 　:：.。、)）」") if len(lines) == 1 else " ".join(lines[1:])
    return m.group(1), rest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    log = os.path.join(cm.HERE, "reason_mock.jsonl") if a.mock else LOG
    people = sorted((p for p in cm.PERSONS if p.get("C")), key=lambda p: (cm.CELLS.index(p["区分"]), p["id"]))
    done = set()
    if os.path.exists(log) and not a.mock:
        for line in open(log, encoding="utf-8"):
            try:
                r = json.loads(line)
                if r.get("status") == "ok":
                    done.add((r["provider"], r["person"]))
            except Exception:
                pass
    elif os.path.exists(log):
        os.remove(log)
    total = len(people) * len(cm.PROVIDERS)
    print(f"理由を言わせる追加の実験：{len(people)}人 × {len(cm.PROVIDERS)}モデル ＝ {total} 回（済み {len(done)}）", flush=True)
    i = fail = 0
    yen = 0.0
    for prov in cm.PROVIDERS:
        print(f"[{prov}] {cm.MODELS[prov]}", flush=True)
        for p in people:
            i += 1
            if (prov, p["id"]) in done:
                continue
            rec = None
            for attempt in range(1, 4):
                try:
                    if a.mock:
                        parsed = ("3\n物価が上がって生活が苦しいから。", "end_turn", "mock", 650, 30)
                    else:
                        parsed = cm.call_sync(prov, "A", build(p))
                    text, stop, served, tin, tout = parsed
                    ans, reason = split(text)
                    rec = {"time": cm.now(), "provider": prov, "model": cm.MODELS[prov], "model_served": served,
                           "status": "ok", "person": p["id"], "cell": p["区分"], "age": p["年齢"],
                           "region": p["地域ブロック"], "city": p["都市区分"], "answer": ans, "reason": reason,
                           "stop": stop, "in_tokens": tin, "out_tokens": tout, "response": text}
                    with open(log, "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    pin, pout = cm.PRICE[prov]
                    yen += ((tin or 0) * pin + (tout or 0) * pout) / 1e6 * cm.YEN_PER_DOLLAR
                    break
                except Exception as e:
                    code = getattr(getattr(e, "response", None), "status_code", None)
                    print(f"  やり直し {attempt}  {str(e)[:200]}", flush=True)
                    if code in (400, 401, 403, 404):
                        break
                    time.sleep(5 * attempt)
            if rec is None:
                fail += 1
                print(f"  [{i}/{total}] NG {p['id']} {p['区分']}", flush=True)
            else:
                print(f"  [{i}/{total}] {p['区分']} {p['年齢']}歳 → {rec['answer']}　{rec['reason'][:40]}", flush=True)
    print(f"費用 約{yen:.1f}円（定価・1ドル{cm.YEN_PER_DOLLAR}円）　失敗 {fail}。")
    print("STATUS: REASON_DONE" if fail == 0 else "STATUS: REASON_WITH_FAILURES")


if __name__ == "__main__":
    main()
