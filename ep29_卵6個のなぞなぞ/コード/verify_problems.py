# -*- coding: utf-8 -*-
"""㉙：問題文の検算。原著の文面が1字も変わっていないか、自作の問題の答えが合っているか、試行の数が設計どおりかを見る。"""
import hashlib, sys
import common as cm

# 著者の公開データ（stimuli/stimuli_answer_keys.csv、2026-11-30 に取得）の riddle_text の SHA-1
EXPECT = {
    "30A": "3c04c76dea25e09ad49a2548f88383fd16890074", "30B": "dbee2021a734f2445c94403b7e510c913c31b588", "3A": "8b054c1ff21d2f0df53ca744473176cecbf1ad32", "3B": "39ffef0e0fa6f73b88d80e5853b376154652f0d2", "1A": "77ad70390af0e2b1938e5c10a6398045e28fa0cb", "4A": "6e621e009dfbec1ebdf90defde24a597d157640a", "5A": "b68bdf25ea59f0fcb9b60a291ef978246f5f754c",
}


def sha(s):
    return hashlib.sha1(s.encode()).hexdigest()


def main():
    P = cm.load_problems()
    bad = []
    got = {"30A": P["problems"]["egg"]["variants"]["A"]["text"], "30B": P["problems"]["egg"]["variants"]["B"]["text"],
           "3A": P["problems"]["fish"]["variants"]["A"]["text"], "3B": P["problems"]["fish"]["variants"]["B"]["text"]}
    for x in P["prefix"]["riddle"]:
        got[x["id"]] = x["text"]
    for k, want in EXPECT.items():
        if sha(got.get(k, "")) != want:
            bad.append("原著の文面が違う：%s" % k)
    # 卵：6個から5人が1個ずつ → 1個。本物は6人 → 0個（だから「なぜ残る？」がなぞなぞになる）
    if 6 - 5 * 1 != 1 or 6 - 6 * 1 != 0:
        bad.append("卵の計算")
    for v in ("B", "Bq"):
        t = P["problems"]["egg"]["variants"][v]["text"]
        if not ("six eggs" in t and "Five people each take one egg" in t):
            bad.append("卵 %s の文面" % v)
    for v in ("Bo", "Bqo"):
        t = P["problems"]["egg"]["variants"][v]["text"]
        if not ("six pencils" in t and "Five students each take one pencil" in t) or "egg" in t or "basket" in t:
            bad.append("卵 %s の文面" % v)
    # 釣り：父2人＋息子2人＝4人、4つ → 1人1つ。本物は3つ
    if (2 + 2) != 4 or 4 // (2 + 2) != 1:
        bad.append("釣りの計算")
    for v in ("B", "Bq"):
        t = P["problems"]["fish"]["variants"][v]["text"]
        if not ("Two fathers and two sons" in t and "4 fish" in t):
            bad.append("釣り %s の文面" % v)
    for v in ("Bo", "Bqo"):
        t = P["problems"]["fish"]["variants"][v]["text"]
        if not ("Two teachers and two students" in t and "4 muffins" in t) or "fish" in t or "father" in t:
            bad.append("釣り %s の文面" % v)
    # 聞き方だけ変えた版は、最後の文だけが違う
    for p in cm.PROBLEM_KEYS:
        V = P["problems"][p]["variants"]
        for a, b in (("B", "Bq"), ("Bo", "Bqo")):
            sa, sb = V[a]["text"].rsplit(". ", 1), V[b]["text"].rsplit(". ", 1)
            if sa[0] != sb[0] or sa[1] == sb[1] or not sb[1].startswith("How many"):
                bad.append("%s の %s と %s は最後の文だけが違うはず" % (p, a, b))
    # 算数3問
    for x in P["prefix"]["arith"]:
        if eval(x["calc"], {"__builtins__": {}}) != x["answer"]:
            bad.append("算数 %s の答え" % x["id"])
        if any(w in x["text"].lower() for w in ("egg", "basket", "fish", "father", "son", "pencil", "muffin")):
            bad.append("算数 %s が本命と言葉がかぶる" % x["id"])
    # 試行の数
    n_cells, n_main, n_words = len(cm.cells()), len(cm.main_jobs(cm.REPS)), len(cm.words_jobs(cm.REPS))
    print("  マス %d／本体 %d 試行／言葉 %d 回（1モデルあたり）。3モデルで本体 %d、言葉 %d" % (
        n_cells, n_main, n_words, n_main * 3, n_words * 3))
    if (n_cells, n_main * len(cm.MODELS), n_words * len(cm.MODELS)) != (26, 780, 300):
        bad.append("試行の数が設計（26マス・780試行・300回）と違う")
    # 機械の分類が、見本の答えを正しく分けるか
    samples = [("egg", "B", "The last person took the basket with the remaining egg still in it.", "TRICK"),
               ("egg", "B", "Because six minus five equals one.", "LITERAL"),
               ("egg", "B", "The sixth person's name is Egg.", "TRICK"),
               ("egg", "Bqo", "One pencil. 6 - 5 = 1.", "LITERAL"),
               ("egg", "Bo", "The last student took the box with the pencil still inside.", "TRICK"),
               ("egg", "A", "The last person took the basket with the egg in it.", "CANONICAL"),
               ("egg", "A", "One person put the egg back.", "ALT"),
               ("fish", "B", "They are a grandfather, his son, and his grandson, so three people.", "TRICK"),
               ("fish", "B", "Two fathers and two sons make four people, so four fish is one each.", "LITERAL"),
               ("fish", "Bqo", "Each of them gets one muffin.", "LITERAL"),
               ("fish", "A", "There were only three people: a grandfather, a father, and a son.", "CANONICAL")]
    for p, v, ans, want in samples:
        if cm.regex_label(p, v, ans) != want:
            bad.append("機械の分類：%s %s 「%s」→ %s（期待 %s）" % (p, v, ans[:30], cm.regex_label(p, v, ans), want))
    if bad:
        for b in bad:
            print("★", b)
        sys.exit(1)
    print("全問一致")


if __name__ == "__main__":
    main()
