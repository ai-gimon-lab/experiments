# -*- coding: utf-8 -*-
"""1,732人の架空の回答者を作る。性×年代の人数は内閣府の表（問14の集計表）と同じ。
地域ブロックと都市規模は、内閣府の総数の比率で、性・年齢とは別にくじで決める（ありえない組み合わせは除く）。"""
import csv, json, random
random.seed(20261127)

CELLS = {}
with open('人間_問14_性年齢.csv', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        if r['区分'] == '総数':
            continue
        CELLS[r['区分']] = int(r['該当者数'])

REGION = {  # 内閣府の地域ブロック（問14の集計表の該当者数）
    '北海道': ('北海道', 70), '東北': ('東北地方', 134), '関東': ('関東地方', 576),
    '北陸': ('北陸地方（新潟・富山・石川・福井）', 80), '東山': ('東山地方（山梨・長野・岐阜）', 69),
    '東海': ('東海地方（静岡・愛知・三重）', 161), '近畿': ('近畿地方', 283), '中国': ('中国地方', 111),
    '四国': ('四国地方', 52), '九州': ('九州地方（沖縄を含む）', 196)}
CITY = {
    '東京都区部': ('東京都区部（東京23区）', 107), '政令指定都市': ('政令指定都市', 373),
    '中都市': ('中都市（人口10万人以上の市）', 742), '小都市': ('小都市（人口10万人未満の市）', 368),
    '町村': ('町村', 142)}

def feasible(rg, ct):
    if ct == '東京都区部':
        return rg == '関東'
    if ct == '政令指定都市':
        return rg not in ('東山', '四国')
    return True

# ありえない組み合わせを除いたうえで、地域と都市規模の両方の比率が内閣府の総数に合うよう重みを調整する（反復比例当てはめ）
W = {(rg, ct): 1.0 for rg in REGION for ct in CITY if feasible(rg, ct)}
for _ in range(500):
    for rg in REGION:
        s_ = sum(v for (r, c), v in W.items() if r == rg)
        for k in [k for k in W if k[0] == rg]:
            W[k] *= REGION[rg][1] / s_
    for ct in CITY:
        s_ = sum(v for (r, c), v in W.items() if c == ct)
        for k in [k for k in W if k[1] == ct]:
            W[k] *= CITY[ct][1] / s_
PAIRS = [(rg, ct, w) for (rg, ct), w in W.items()]

def age_in(band):
    if band == '18～29歳':
        return random.randint(18, 29)
    if band == '70歳以上':
        sub = random.choices([(70, 74), (75, 79), (80, 89)], weights=[157, 154, 181])[0]
        return random.randint(*sub)
    lo = int(band[:2])
    return random.randint(lo, lo + 9)

people = []
for cell, n in CELLS.items():
    sex, band = cell.split(' ')
    for _ in range(n):
        rg, ct, _w = random.choices(PAIRS, weights=[w for *_x, w in PAIRS])[0]
        people.append({'性別': sex, '年代': band, '区分': cell, '年齢': age_in(band),
                       '地域': REGION[rg][0], '地域ブロック': rg,
                       '都市規模': CITY[ct][0], '都市区分': ct})
random.shuffle(people)
for i, p in enumerate(people, 1):
    p['id'] = f'P{i:04d}'
# C：各区分から5人
for cell in CELLS:
    members = [p for p in people if p['区分'] == cell]
    for p in random.sample(members, 5):
        p['C'] = True
json.dump(people, open('personas.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(people), sum(1 for p in people if p.get('C')))
