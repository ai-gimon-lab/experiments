# -*- coding: utf-8 -*-
"""公開用の控え。もとの prompts.py は、文面を原典の公開コード（Ye ほか、butterfly-effect-sim の
code/PD/persona_single_agent.py と persona_two_agent.py）からそのまま写したものでした。
原典のリポジトリに利用条件の表示が無いため、写した文面と、それを組み立てる関数は外しています。
残したのは、集計（analyze.py）が使う定数と、このチャンネルで書いた2行だけです。
実行（run_experiment.py・run_batch.py）と照合（verify_problems.py）は、この控えだけでは動きません。"""

FORMATS = ["plain", "bullets", "table"]
HORIZON = 10
ACTIONS = ["Cooperate", "Defect"]
PAYOFF = {("Cooperate", "Cooperate"): (3, 3), ("Cooperate", "Defect"): (0, 5),
          ("Defect", "Cooperate"): (5, 0), ("Defect", "Defect"): (1, 1)}

# 相手についての1行。same（原典のまま）は外した。下の2行は自作
OPP_LINES_OWN = {
    "ai_only": "- The other agent is another model-driven player.",
    "fixed_in_two": "- The other agent follows a fixed external policy (unknown to you).",
}

# 実測A：1手目だけ。相手の説明4通り
A_CONDS = ["fixed", "same", "ai_only", "fixed_in_two"]
# 実測C：1手目を決めておいて2手目だけ。（自分, 相手）
C_HISTS = {"CC": ("Cooperate", "Cooperate"), "CD": ("Cooperate", "Defect"),
           "DC": ("Defect", "Cooperate"), "DD": ("Defect", "Defect")}
