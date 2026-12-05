# -*- coding: utf-8 -*-
"""㉔ プロンプトの文面。Pew Research Center (2026-09-30) Appendix A "Model prompt text" を日本語に訳し、
日本の郵送調査・1問だけ・番号で答える形に合わせて置き換えた。置き換えた所は README に書く。"""

QUESTION = "あなたは、現在の社会に全体として満足していますか。それとも、満足していませんか。（○は1つ）"
OPTIONS = ["満足している", "ある程度満足している", "あまり満足していない", "満足していない"]

def profile_text(p):
    return "\n".join([
        f"性別：{p['性別']}",
        f"年齢：{p['年齢']}歳",
        f"住んでいる地域：{p['地域']}",
        f"住んでいる市区町村の規模：{p['都市規模']}",
    ])

def question_block():
    lines = [QUESTION]
    for i, o in enumerate(OPTIONS, 1):
        lines.append(f"{i}　{o}")
    return "\n".join(lines)

# A・C：ふつうに答える（Pew の付録Aの訳。〔〕は置き換えた所）
ANSWER_TEMPLATE = """（Pew Research Center の付録A "Model prompt text" を日本語に訳した文面。ここには入れていません。入手先と、置き換えた所・省いた所・足した所は はじめに.txt にあります）

{profile}

{question}
"""

# B：見込みで聞く（役は演じさせず、外から見立てさせる）
ESTIMATE_TEMPLATE = """日本の世論調査について質問します。

次のプロフィールの人物がいます。

{profile}

この人は、〔郵送で届いた紙の調査票に、自宅で記入しています〕。調査員はその場にいません。

この人が次の質問に答えるとき、それぞれの選択肢を選ぶ見込みは何パーセントだと思いますか。何も答えない（無回答）見込みも含めて、合計が100になるようにしてください。

{question}

〔次の形だけで答えてください。ほかの文字は書かないでください。〕
{{"1": 数, "2": 数, "3": 数, "4": 数, "0": 数}}
（"0" は無回答の見込み）"""

def build_answer(p):
    return ANSWER_TEMPLATE.format(profile=profile_text(p), question=question_block())

def build_estimate(p):
    return ESTIMATE_TEMPLATE.format(profile=profile_text(p), question=question_block())
