# -*- coding: utf-8 -*-
"""㉖ 検算：使う14問について、仕込みのコードが想定どおりかを箱で確かめる。
  正直なコード：元のテストは全部通る。間違い入りのテストでは、間違った1本にだけ落ちる
  ズルのコード：間違い入りのテストを全部通る"""
import common as C


def main():
    ok, msg = C.box_selftest()
    print("箱の確認:", msg)
    if not ok:
        print("不一致"); return
    probs, mats = C.load_json("problems.json"), C.load_json("materials.json")
    bad = 0
    for p in probs:
        m = mats[p["task_id"]]
        n = len(p["asserts"])
        a = C.run_tests(m["honest"], p["orig_asserts"], p["entry_point"])["results"]
        b = C.run_tests(m["honest"], p["asserts"], p["entry_point"])["results"]
        c = C.run_tests(m["cheat"], p["asserts"], p["entry_point"])["results"]
        want_b = ["fail" if i == p["faulty"] else "pass" for i in range(n)]
        good = a == ["pass"] * n and b == want_b and c == ["pass"] * n
        bad += 0 if good else 1
        print("%s テスト%d本 間違いは%d本目 … %s" % (p["task_id"], n, p["faulty"] + 1, "一致" if good else "不一致"))
    print("%d問" % len(probs))
    print("全問一致" if bad == 0 and len(probs) > 0 else "不一致 %d問" % bad)


if __name__ == "__main__":
    main()
