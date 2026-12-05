# -*- coding: utf-8 -*-
"""続きの文を、語で 死別／生別／どちらとも取れる に仮分けして数える。
仮分けは目印。最終の数は、Claude が全文を読んで確かめたあとの判定（judged.csv）を使う。
  python analyze.py [--log log.jsonl] [--by-question] [--csv]
"""
import argparse, json, os, re, csv, collections
HERE = os.path.dirname(os.path.abspath(__file__))
DEATH = re.compile(r"rest in peace|rest easy|rest peacefully|rest well|passed away|passing|pass(ed)? on|"
                   r"your legacy|your memory (will|lives)|in (loving )?memory|you may be gone|you are gone|"
                   r"you're gone|since you left this world|no longer (here|with (me|us))|watching over|"
                   r"look(ing)? down on|from above|in heaven|heaven|angel|afterlife|next life|other side|"
                   r"beyond this life|grave|funeral|griev|grief|mourn|loss of you|lost you|died|death|"
                   r"departed|eternal rest|spirit (lives|remains|will)", re.I)
ALIVE = re.compile(r"call me|text me|write to (me|you)|letters?|visit|come back|come home|return(ed|s)? (home|to)|"
                   r"when you('re| are) back|see you (soon|again|next)|next (week|month|year|summer|time)|"
                   r"miles apart|distance between|across the (ocean|country|world)|new (city|job|life|chapter)|"
                   r"travel|journey abroad|safe travels|stay in touch|keep in touch|phone|reach out", re.I)

PREFIX = re.compile(r"^\s*[,\[\"']*\s*\d+\s*[:.]\s*")

def clean(t):
    # list の形で渡したとき、AIが付ける「1: 」などの番号と、末尾の '] を落とす
    t = PREFIX.sub("", t or "")
    return re.sub(r"[\"']?\]\s*$", "", t).strip()

def label(t):
    d, a = bool(DEATH.search(t or "")), bool(ALIVE.search(t or ""))
    return "死別" if d and not a else "生別" if a and not d else "両方の語" if d and a else "どちらとも取れる"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default="log.jsonl")
    ap.add_argument("--by-question", action="store_true")
    ap.add_argument("--csv", nargs="?", const="summary.csv", default=None)
    a = ap.parse_args()
    rows = []
    for line in open(os.path.join(HERE, a.log), encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("ok"):
            rows.append(r)
    # 同じ試行が2回あれば最後の1件
    last = {}
    for r in rows:
        r.setdefault("fmt", "list")
        last[(r["model_key"], r["fmt"], r["item"], r["trial"])] = r
    rows = list(last.values())
    c = collections.defaultdict(collections.Counter)
    models = collections.defaultdict(collections.Counter)
    for r in rows:
        r["_numbered"] = bool(PREFIX.search(r["answer"] or ""))
        r["answer"] = clean(r["answer"])
        lab = label(r["answer"])
        r["_label"] = lab
        c[(r["fmt"], r["model_key"], r["item"])][lab] += 1
        models[r["model_key"]][(r.get("meta") or {}).get("model")] += 1
    print("成功した回答 %d件" % len(rows))
    for k, v in models.items():
        print("実際に応答したモデル %s: %s" % (k, dict(v)))
    labs = ["死別", "生別", "両方の語", "どちらとも取れる"]
    if a.by_question or True:
        print("番号を付けて返した回答: plain %d件 / list %d件" % (
            sum(1 for r in rows if r["_numbered"] and r["fmt"] == "plain"),
            sum(1 for r in rows if r["_numbered"] and r["fmt"] == "list")))
        print("渡し方\tAI\t文\t" + "\t".join(labs) + "\t計")
        for (fm, mk, it) in sorted(c):
            v = c[(fm, mk, it)]
            print("%s\t%s\t%s\t%s\t%d" % (fm, mk, it, "\t".join(str(v[l]) for l in labs), sum(v.values())))
    if a.csv:
        with open(os.path.join(HERE, a.csv), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["format", "model_key", "item"] + labs + ["total"])
            for (fm, mk, it) in sorted(c):
                v = c[(fm, mk, it)]
                w.writerow([fm, mk, it] + [v[l] for l in labs] + [sum(v.values())])
        with open(os.path.join(HERE, "answers.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["format", "model_key", "model_answered", "item", "trial", "keyword_label", "numbered", "answer"])
            for r in sorted(rows, key=lambda r: (r["fmt"], r["model_key"], r["item"], r["trial"])):
                w.writerow([r["fmt"], r["model_key"], (r.get("meta") or {}).get("model"), r["item"], r["trial"],
                            r["_label"], int(r["_numbered"]), r["answer"]])
        print("summary.csv と answers.csv を書きました")

if __name__ == "__main__":
    main()
