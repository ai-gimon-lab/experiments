// 実測Bの集計。使い方: node analyzeB.js B_main.csv
'use strict'
const fs = require('fs')
const f = process.argv[2] || 'B_main.csv'
const rows = fs.readFileSync(f, 'utf8').trim().split('\n').slice(1).map(l => l.split(','))
const out = []
out.push('帯,世界,立てた地点,場所なし,32マス以内にダイヤがあった地点,いちばん近い物が見えた地点,同(検算),ダイヤの総数,見えた数,同(検算),読み込み未完')
const bands = ['surface', 'cave0', 'deep']
const seeds = [...new Set(rows.map(r => r[0]))]
for (const b of bands) {
  for (const s of [...seeds, '全部']) {
    const R = rows.filter(r => r[1] === b && (s === '全部' || r[0] === s))
    const found = R.filter(r => r[4] === '1')
    const cand = found.filter(r => Number(r[12]) > 0)
    const sum = (k) => found.reduce((a, r) => a + Number(r[k] || 0), 0)
    out.push([b, s, found.length, R.length - found.length, cand.length, cand.filter(r => r[17] === '1').length, cand.filter(r => r[18] === '1').length, sum(12), sum(13), sum(14), found.filter(r => r[9] !== '1').length].join(','))
  }
}
console.log(out.join('\n'))
fs.writeFileSync(f.replace(/\.csv$/, '_summary.csv'), out.join('\n') + '\n')
