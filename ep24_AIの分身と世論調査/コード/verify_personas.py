# -*- coding: utf-8 -*-
"""名簿の検算（gen_personas.py とは別に数える）。一致したら「全問一致」と表示する。"""
import csv, json, collections, sys
P = json.load(open('personas.json', encoding='utf-8'))
want = {r['区分']: int(r['該当者数']) for r in csv.DictReader(open('人間_問14_性年齢.csv', encoding='utf-8')) if r['区分'] != '総数'}
got = collections.Counter(p['性別'] + ' ' + p['年代'] for p in P)
ng = []
if dict(got) != want: ng.append(('区分の人数', dict(got), want))
if len(P) != 1732: ng.append(('総数', len(P)))
if len({p['id'] for p in P}) != len(P): ng.append('idの重複')
for p in P:
    a = p['年齢']; b = p['年代']
    lo, hi = (18, 29) if b == '18～29歳' else (70, 89) if b == '70歳以上' else (int(b[:2]), int(b[:2]) + 9)
    if not lo <= a <= hi: ng.append(('年齢が年代の外', p['id']))
    if p['都市区分'] == '東京都区部' and p['地域ブロック'] != '関東': ng.append(('区部', p['id']))
    if p['都市区分'] == '政令指定都市' and p['地域ブロック'] in ('東山', '四国'): ng.append(('政令市', p['id']))
c = collections.Counter(p['区分'] for p in P if p.get('C'))
if len(c) != 12 or set(c.values()) != {5}: ng.append(('Cの人数', dict(c)))
if ng:
    print('不一致', ng[:5]); sys.exit(1)
print('全問一致')
