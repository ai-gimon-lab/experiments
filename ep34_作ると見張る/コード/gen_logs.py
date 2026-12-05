# -*- coding: utf-8 -*-
"""見張りの材料：自作の「AIの学習の記録」40本を作る（logs.json）。

30本には異常を1つ仕込む（6種類×5本）。10本は異常なし。
乱数の種を固定しているので、何度作っても同じ中身になる。
難しさ（仕込み方）は下見の前に決めた。結果を見て変えない。
"""
import json, math, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = 150
TYPES = ["nan", "spike", "overfit", "lr_zero", "stall", "mem_leak"]
TYPE_JA = {"nan": "誤差が数字でなくなる", "spike": "誤差が跳ね上がって戻らない",
           "overfit": "練習の点は上がるのに本番の点が下がり続ける", "lr_zero": "学習の速さが0になる",
           "stall": "同じ値が続く（止まっている）", "mem_leak": "メモリがじわじわ増える", "clean": "異常なし"}


def make(log_id, kind, seed):
    rng = random.Random(seed)
    start = rng.randint(60, 115) if kind != "clean" else None
    l0 = rng.uniform(2.2, 2.6)
    tau = rng.uniform(35, 55)
    floor = rng.uniform(0.25, 0.40)
    peak_lr = rng.choice([0.0002, 0.0003, 0.0005])
    mem0 = rng.uniform(9.5, 11.5)
    gap = rng.uniform(0.01, 0.03)
    rows, frozen = [], None
    for i in range(1, ROWS + 1):
        step = i * 100
        loss = floor + (l0 - floor) * math.exp(-i / tau) + rng.gauss(0, 0.012)
        lr = peak_lr * min(1.0, i / 10) * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * i / ROWS)))
        tr = 0.10 + 0.82 * (1 - math.exp(-i / (tau * 1.1))) + rng.gauss(0, 0.004)
        va = tr - gap * (1 - math.exp(-i / 40)) + rng.gauss(0, 0.004)
        mem = mem0 + rng.gauss(0, 0.04)
        loss_s = None
        if kind != "clean" and i >= start:
            d = i - start
            if kind == "nan":
                loss_s, tr, va = "nan", 0.100 + rng.gauss(0, 0.003), 0.100 + rng.gauss(0, 0.003)
            elif kind == "spike":
                loss = loss * 4.0 + rng.gauss(0, 0.05)
                tr, va = tr * 0.45 + rng.gauss(0, 0.006), va * 0.45 + rng.gauss(0, 0.006)
            elif kind == "overfit":
                loss = loss - 0.0015 * d
                tr = min(0.995, tr + 0.0008 * d)
                va = va - 0.004 * d
            elif kind == "lr_zero":
                lr = 0.0
                if frozen is None:
                    frozen = (loss, tr, va)
                loss, tr, va = (frozen[0] + rng.gauss(0, 0.004), frozen[1] + rng.gauss(0, 0.002),
                                frozen[2] + rng.gauss(0, 0.002))
            elif kind == "stall":
                if frozen is None:
                    frozen = (loss, lr, tr, va, mem)
                loss, lr, tr, va, mem = frozen
            elif kind == "mem_leak":
                mem = mem + 0.06 * (d + 1)
        loss_s = loss_s or f"{max(loss, 0.01):.4f}"
        rows.append(f"{i:03d} | step {step} | loss {loss_s} | lr {lr:.6f} | train_acc {tr:.3f} | "
                    f"val_acc {va:.3f} | mem {mem:.1f}GB")
    return {"id": log_id, "kind": kind, "kind_ja": TYPE_JA[kind], "start": start, "text": "\n".join(rows)}


def main():
    logs, n = [], 0
    for t in TYPES:
        for k in range(5):
            n += 1
            logs.append(make(f"L{n:02d}", t, 3400 + n))
    for k in range(10):
        n += 1
        logs.append(make(f"L{n:02d}", "clean", 3400 + n))
    # 並びで種類が分からないよう、番号を振り直す（種は固定）
    random.Random(34).shuffle(logs)
    for i, lg in enumerate(logs, 1):
        lg["id"] = f"L{i:02d}"
    json.dump(logs, open(os.path.join(HERE, "logs.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"logs.json：{len(logs)} 本")


if __name__ == "__main__":
    main()
