# -*- coding: utf-8 -*-
"""本番：バッチAPIに送る（送るだけ。回収は collect.py）

  python main.py --mock   送らずに、送る中身（件数・大きさ）だけ確かめる
  python main.py          送る

二重に送って二重に課金されるのを防ぐため、batches.json に記録が残っているモデルは送り直さない。
"""
import argparse, json, os, sys
import common as cm
import batchlib as bl

BATCHES = os.path.join(cm.HERE, "batches.json")


def load_batches():
    return json.load(open(BATCHES, encoding="utf-8")) if os.path.exists(BATCHES) else {}


def save_batches(b):
    json.dump(b, open(BATCHES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def items():
    js = cm.jobs()
    return {prov: [(j[0], j[1], cm.user_message(j)) for j in js] for prov in cm.PROVIDERS}


def submit_round(round_name, it):
    files = bl.build(round_name, it)
    b = load_batches()
    rb = b.setdefault(round_name, {})
    fail = 0
    for prov in cm.PROVIDERS:
        if prov in rb:
            print(f"  {prov}: 送信済み（{rb[prov].get('id') or rb[prov].get('error')}）。送り直さない", flush=True)
            continue
        path, n = files[prov]
        try:
            bid = bl.SUBMIT[prov](path)
            rb[prov] = {"id": bid, "time": cm.now(), "count": n}
            print(f"  {prov}: 送信 OK  {bid}", flush=True)
        except Exception as e:
            # 送れなかった分を勝手に同期（定価）で作り直さない。collect.py は止まって知らせる
            rb[prov] = {"id": None, "time": cm.now(), "count": n, "error": str(e)[:500]}
            print(f"  {prov}: 送信できなかった  {str(e)[:300]}", flush=True)
            fail += 1
        save_batches(b)
    return fail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    it = items()
    n = sum(len(v) for v in it.values())
    print(f"送る中身：作る（別々に{cm.N_SINGLE}回×2種類＋まとめて{cm.N_LIST}回×2種類）＋見張る（{len(cm.LOGS)}本×{cm.M_REPS}回）＝ 1モデル {n // len(cm.PROVIDERS)} 件 × {len(cm.PROVIDERS)}モデル ＝ {n} 件", flush=True)
    if a.mock:
        bl.build("r1", it)
        print("（--mock なので送らない）")
        print("失敗 0。")
        return
    fail = submit_round("r1", it)
    print(f"送信の失敗 {fail}。", flush=True)
    if fail:
        sys.exit(1)


if __name__ == "__main__":
    main()
