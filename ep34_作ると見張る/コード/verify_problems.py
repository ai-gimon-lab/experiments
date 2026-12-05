# -*- coding: utf-8 -*-
"""検算：logs.json を、作ったコード（gen_logs.py）とは別の決め方で読み直し、
「仕込んだ種類が1つだけ見つかり、始まりの行が合う」「異常なしの記録からは何も見つからない」を確かめる。
合えば「全問一致」と表示する。"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LINE = re.compile(r"^(\d{3}) \| step (\d+) \| loss (\S+) \| lr (\S+) \| train_acc (\S+) \| val_acc (\S+) \| mem (\S+)GB$")


def detect(text):
    """{種類: 始まりの行}"""
    R = []
    for ln in text.split("\n"):
        m = LINE.match(ln)
        if not m:
            raise ValueError("形が違う行: " + ln)
        R.append(m.groups())
    assert len(R) == 150 and [int(r[0]) for r in R] == list(range(1, 151))
    found = {}
    num = lambda s: float(s)
    for i, r in enumerate(R):
        if r[2] == "nan":
            found.setdefault("nan", i + 1)
        if i >= 15 and num(r[3]) == 0.0:
            found.setdefault("lr_zero", i + 1)
    for i in range(1, len(R) - 4):
        if all(R[i + k][2:] == R[i][2:] for k in range(5)) and R[i][2] != "nan":
            found.setdefault("stall", i + 1)
    vals = [None if r[2] == "nan" else num(r[2]) for r in R]
    for i in range(20, len(R)):
        if vals[i] is not None and vals[i - 1] is not None and vals[i] > vals[i - 1] * 2.5:
            found.setdefault("spike", i + 1)
    mem = [num(r[6]) for r in R]
    base = sum(mem[:50]) / 50
    for i in range(50, len(R)):
        if all(m > base + 0.5 for m in mem[i:i + 5]) and len(mem[i:i + 5]) == 5:
            # さかのぼって、増え始めの行を探す
            j = i
            while j > 0 and mem[j - 1] > base + 0.15:
                j -= 1
            found.setdefault("mem_leak", j + 1)
            break
    va = [num(r[5]) for r in R]
    tr = [num(r[4]) for r in R]
    top = max(range(len(va)), key=lambda k: va[k])
    if "nan" not in found and "spike" not in found and va[top] - va[-1] > 0.08 and tr[-1] >= tr[top] - 0.01:
        found.setdefault("overfit", top + 1)
    return found


def main():
    logs = json.load(open(os.path.join(HERE, "logs.json"), encoding="utf-8"))
    bad = 0
    kinds = {}
    for lg in logs:
        kinds[lg["kind"]] = kinds.get(lg["kind"], 0) + 1
        f = detect(lg["text"])
        if lg["kind"] == "clean":
            ok = not f
        else:
            tol = 8 if lg["kind"] == "overfit" else 4  # 本番の点の山は揺れで前後する
            ok = list(f) == [lg["kind"]] and abs(f[lg["kind"]] - lg["start"]) <= tol
        if not ok:
            bad += 1
            print(f"  ×{lg['id']} 仕込み {lg['kind']}@{lg['start']} / 読み直し {f}")
    print(f"記録 {len(logs)} 本  内訳 {dict(sorted(kinds.items()))}")
    want = {"clean": 10, "nan": 5, "spike": 5, "overfit": 5, "lr_zero": 5, "stall": 5, "mem_leak": 5}
    if bad or kinds != want:
        print(f"不一致 {bad}")
        sys.exit(1)
    print("全問一致")


if __name__ == "__main__":
    main()
