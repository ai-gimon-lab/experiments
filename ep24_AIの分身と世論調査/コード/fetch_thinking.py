# -*- coding: utf-8 -*-
"""追加の回収：Claude のバッチ結果から、答える前に考えた跡（thinking）を取り直す。APIの料金はかからない。
本番の回収（collect.py）は答えの文字だけを log.jsonl に書いたので、考えた跡は残っていなかった。
結果は thinking_anthropic.jsonl（1行1回答）。log.jsonl は書き換えない。"""
import json, os, sys
import requests
import common as cm

OUT = os.path.join(cm.HERE, "thinking_anthropic.jsonl")
b = json.load(open(os.path.join(cm.HERE, "batches.json"), encoding="utf-8"))
bid = b["r1"]["anthropic"]["id"]
h = {"x-api-key": cm.key("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"}
print(f"バッチ {bid} を確認中…", flush=True)
r = requests.get(f"https://api.anthropic.com/v1/messages/batches/{bid}", headers=h, timeout=120)
if r.status_code != 200:
    print(f"確認できなかった {r.status_code} {r.text[:300]}"); print("STATUS: FAILED"); sys.exit(1)
j = r.json()
url = j.get("results_url")
if not url:
    print(f"結果がもう残っていない（{j.get('processing_status')}）"); print("STATUS: NO_RESULTS"); sys.exit(1)
print("結果を取得中…（数十秒）", flush=True)
c = requests.get(url, headers=h, timeout=1200)
c.raise_for_status()
c.encoding = "utf-8"
n = with_text = redacted = 0
kinds = {}
with open(OUT, "w", encoding="utf-8") as f:
    for line in c.text.splitlines():
        if not line.strip():
            continue
        o = json.loads(line)
        res = o.get("result") or {}
        if res.get("type") != "succeeded":
            continue
        jid = o.get("custom_id")
        if jid.split("_")[0] not in cm.PERSON:
            continue
        blocks = res["message"].get("content", [])
        think = "\n".join(bl.get("thinking", "") for bl in blocks if bl.get("type") == "thinking")
        text = "".join(bl.get("text", "") for bl in blocks if bl.get("type") == "text")
        for bl in blocks:
            kinds[bl.get("type")] = kinds.get(bl.get("type"), 0) + 1
        red = sum(1 for bl in blocks if bl.get("type") == "redacted_thinking")
        pid, tag = jid.split("_")
        p = cm.PERSON[pid]
        f.write(json.dumps({"job": jid, "person": pid, "kind": tag[0], "cell": p["区分"], "age": p["年齢"],
                            "region": p["地域ブロック"], "city": p["都市区分"], "response": text,
                            "thinking": think, "redacted_blocks": red}, ensure_ascii=False) + "\n")
        n += 1
        with_text += 1 if think.strip() else 0
        redacted += 1 if red else 0
        if n % 500 == 0:
            print(f"  {n} 件", flush=True)
print(f"書き出し {n} 件（考えた跡の文があるもの {with_text} 件、伏せられたもの {redacted} 件）　中身の種類 {kinds}")
print("STATUS: THINKING_SAVED" if with_text else "STATUS: NO_THINKING_TEXT")
