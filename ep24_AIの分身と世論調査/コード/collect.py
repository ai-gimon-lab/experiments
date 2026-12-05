# -*- coding: utf-8 -*-
"""回収：バッチの結果を取りに行き、log.jsonl に書く。

- まだ処理中なら「まだ」と表示して終わる（あとでもう一度実行する）
- バッチの中で失敗した分だけ同期で作り直す（上限 SYNC_LIMIT 件）
- バッチそのものを送れなかったモデルは、同期で作り直さない（定価になるため）。止まって知らせる
- 何度実行しても同じ回答を二重に書かない
"""
import os, sys, time
import common as cm
import batchlib as bl
import main as mn

LOG = os.path.join(cm.HERE, "log.jsonl")
SYNC_LIMIT = 100


def main():
    if not os.path.exists(mn.BATCHES):
        print("★batches.json がない（本番をまだ送っていない）")
        print("STATUS: STOP_NOT_SUBMITTED")
        sys.exit(1)
    b = mn.load_batches()
    rb = b.get("r1") or {}
    ok = cm.load_ok(LOG)
    print(f"済み {len(ok)} 件", flush=True)
    info = {j[0]: j for j in cm.jobs()}
    not_sent = [pv for pv in cm.PROVIDERS if not (rb.get(pv) or {}).get("id")]
    waiting = False
    for prov in cm.PROVIDERS:
        rec = rb.get(prov)
        if not rec or not rec.get("id") or rec.get("collected"):
            continue
        try:
            fin, results = bl.FETCH[prov](rec)
        except Exception as e:
            print(f"  {prov}: 確認できなかった  {str(e)[:300]}", flush=True)
            fin, results = False, []
        if fin:
            for jid, body, err in results:
                if jid not in info or cm.usable(ok.get((prov, jid))):
                    continue
                if body is None:
                    cm.log_error(LOG, prov, jid, err, "batch")
                    continue
                try:
                    ok[(prov, jid)] = cm.record(LOG, prov, info[jid], cm.parse(prov, body), "batch", {"batch": rec["id"]})
                except Exception as e:
                    cm.log_error(LOG, prov, jid, e, "batch")
            rec["collected"] = cm.now()
        else:
            waiting = True
        mn.save_batches(b)
    if waiting:
        print("まだ処理中のモデルがある。時間をおいて 3_collect.bat をもう一度実行する。")
        print("STATUS: WAITING")
        return

    sent = [pv for pv in cm.PROVIDERS if (rb.get(pv) or {}).get("id")]
    left = [(pv, j) for pv in sent for j in info.values() if not cm.usable(ok.get((pv, j[0])))]
    if len(left) > SYNC_LIMIT:
        print(f"★バッチで取れなかった分が {len(left)} 件あり、多すぎる（上限 {SYNC_LIMIT}）。同期では作り直さない。")
        print("STATUS: STOP_TOO_MANY_MISSING")
        sys.exit(1)
    if left:
        print(f"同期で作り直す：{len(left)} 件", flush=True)
    fail = 0
    for i, (prov, job) in enumerate(left, 1):
        good = False
        for attempt in range(1, 4):
            try:
                ok[(prov, job[0])] = cm.record(LOG, prov, job, cm.call_sync(prov, job[2], cm.user_message(job[1], job[2])), "sync")
                good = True
                break
            except Exception as e:
                cm.log_error(LOG, prov, job[0], e, "sync")
                code = getattr(getattr(e, "response", None), "status_code", None)
                if code in (400, 401, 403, 404):
                    break
                time.sleep(5 * attempt)
        print(f"[{i}/{len(left)}] {'OK ' if good else 'NG '}{prov} {job[0]}", flush=True)
        fail += 0 if good else 1
    total = len(info) * len(cm.PROVIDERS)
    got = sum(1 for pv in cm.PROVIDERS for j in info if cm.usable(ok.get((pv, j))))
    print(f"回収済み {got} / {total} 件", flush=True)
    print(f"失敗 {fail}。", flush=True)
    if not_sent:
        print(f"★バッチを送れていないモデルがある：{', '.join(not_sent)}（Claude に連絡）")
        print("STATUS: COLLECTED_PARTIAL")
    else:
        print("STATUS: COLLECTED" if fail == 0 else "STATUS: COLLECTED_WITH_FAILURES")


if __name__ == "__main__":
    main()
