// 実測B：ふつうの世界で、道具が選ぶダイヤは、その場所から見えていたか
// 使い方: node expB.js [--pilot]
'use strict'
const fs = require('fs')
const path = require('path')
const ENV = process.env.MC_ENV_DIR || path.join(__dirname, '..', '_minecraft_env')
const mc = require(path.join(ENV, 'lib', 'mcenv.js'))
const { sleep } = mc
const NAME = 'bot'

// 高さの帯（測る前に決めた。台詞に使うのは deep）
const BANDS = [
  { name: 'surface', range: null, nominal: 120 },
  { name: 'cave0', range: [-8, 8], nominal: 0 },
  { name: 'deep', range: [-58, -42], nominal: -50 }
]
const ORE_NAMES = ['diamond_ore', 'deepslate_diamond_ore']
const AIR = new Set(['air', 'cave_air'])
// 地点の間隔。下見では32で、となりの地点と32マスの範囲が重なった（同じダイヤを何度も数える）ので、重ならない80に広げた
const SPACING = 80

function columns () {
  const list = []
  for (let i = -7; i <= 7; i++) for (let j = -7; j <= 7; j++) list.push([i, j])
  list.sort((a, b) => Math.max(Math.abs(a[0]), Math.abs(a[1])) - Math.max(Math.abs(b[0]), Math.abs(b[1])) || a[0] - b[0] || a[1] - b[1])
  return list
}

// 立てる場所：下が固いブロックで、足と頭の2マスが空気。決めた順に探して最初の1つ
function findSpot (bot, Vec3, band, cx, cz) {
  const at = (x, y, z) => bot.blockAt(new Vec3(x, y, z), false)
  const ok = (x, y, z) => {
    const under = at(x, y - 1, z); const feet = at(x, y, z); const head = at(x, y + 1, z)
    return under && feet && head && under.boundingBox === 'block' && AIR.has(feet.name) && AIR.has(head.name) ? under.name : null
  }
  if (!band.range) {
    // 地表：上から見て最初の「空気でないブロック」（水・葉も含む）の上
    for (let y = 318; y >= -63; y--) {
      const under = at(cx, y - 1, cz)
      if (!under) return null
      if (AIR.has(under.name) || under.name === 'void_air') continue
      return { x: cx, y, z: cz, under: under.name }
    }
    return null
  }
  const mid = Math.round((band.range[0] + band.range[1]) / 2)
  const ys = []
  for (let d = 0; mid - d >= band.range[0] || mid + d <= band.range[1]; d++) { if (mid - d >= band.range[0]) ys.push(mid - d); if (d > 0 && mid + d <= band.range[1]) ys.push(mid + d) }
  for (let r = 0; r <= 6; r++) {
    for (let dx = -r; dx <= r; dx++) {
      for (let dz = -r; dz <= r; dz++) {
        if (Math.max(Math.abs(dx), Math.abs(dz)) !== r) continue
        for (const y of ys) { const u = ok(cx + dx, y, cz + dz); if (u) return { x: cx + dx, y, z: cz + dz, under: u } }
      }
    }
  }
  return null
}

async function waitLoaded (bot, Vec3, x, y, z) {
  // 32マスの範囲にかかる区画が、全部届いているか
  const pts = []
  for (let cx = Math.floor((x - 33) / 16); cx <= Math.floor((x + 33) / 16); cx++) for (let cz = Math.floor((z - 33) / 16); cz <= Math.floor((z + 33) / 16); cz++) pts.push([cx * 16 + 8, cz * 16 + 8])
  for (let k = 0; k < 240; k++) {
    if (pts.every(([px, pz]) => bot.blockAt(new Vec3(px, 0, pz), false))) return true
    await sleep(250)
  }
  return false
}

async function tpAndWait (ctl, bot, Vec3, x, y, z) {
  ctl.tp(NAME, x + 0.5, y, z + 0.5)
  let arrived = false
  for (let k = 0; k < 300; k++) {
    const p = bot.entity.position
    if (Math.abs(p.x - (x + 0.5)) < 0.01 && Math.abs(p.y - y) < 0.01 && Math.abs(p.z - (z + 0.5)) < 0.01) { arrived = true; break }
    await sleep(100)
  }
  return (await waitLoaded(bot, Vec3, x, y, z)) && arrived
}

async function runB ({ ctl, bot, seed, origin, perBand, outCsv, detailCsv, log }) {
  const Vec3 = mc.req('vec3')
  const ids = ORE_NAMES.map(n => bot.mcData.blocksByName[n].id)
  const header = 'seed,band,col_i,col_j,found,x,y,z,under,loaded,n_ore,n_deepslate,n_all,n_visible,n_visible_check,nearest_type,nearest_dist,nearest_visible,nearest_visible_check,unknown'
  if (!fs.existsSync(outCsv)) fs.writeFileSync(outCsv, header + '\n')
  if (!fs.existsSync(detailCsv)) fs.writeFileSync(detailCsv, 'seed,band,x,y,z,ore_type,ore_x,ore_y,ore_z,dist,visible,visible_check\n')
  const done = new Set(); const count = {}
  for (const l of fs.readFileSync(outCsv, 'utf8').split('\n').slice(1)) {
    if (!l.trim()) continue
    const c = l.split(',')
    if (c[0] !== String(seed)) continue
    done.add(c[1] + '|' + c[2] + '|' + c[3])
    if (c[4] === '1') count[c[1]] = (count[c[1]] || 0) + 1
  }
  bot.physicsEnabled = false
  for (const [i, j] of columns()) {
    const need = BANDS.filter(b => (count[b.name] || 0) < perBand && !done.has(b.name + '|' + i + '|' + j))
    if (BANDS.every(b => (count[b.name] || 0) >= perBand)) break
    if (!need.length) continue
    const cx = origin[0] + i * SPACING; const cz = origin[1] + j * SPACING
    for (const band of need) {
      await tpAndWait(ctl, bot, Vec3, cx, band.nominal, cz)
      const spot = findSpot(bot, Vec3, band, cx, cz)
      if (!spot) { fs.appendFileSync(outCsv, [seed, band.name, i, j, 0, cx, '', cz, '', '', '', '', '', '', '', '', '', '', '', ''].join(',') + '\n'); continue }
      const loaded = await tpAndWait(ctl, bot, Vec3, spot.x, spot.y, spot.z)
      await sleep(200)
      const pos = bot.entity.position
      const blockAt = mc.blockAtOf(bot)
      const eye = mc.eyeOf(pos)
      // Voyager の道具と同じ探し方（32ブロック以内、最大1024個）。名前ごとに探す
      const rows = []
      for (let k = 0; k < ORE_NAMES.length; k++) {
        for (const p of bot.findBlocks({ matching: [ids[k]], maxDistance: 32, count: 1024 })) {
          const dist = pos.distanceTo(p)
          rows.push({ type: ORE_NAMES[k], p, dist, v: mc.vis.visible(blockAt, eye, [p.x, p.y, p.z], 'dda'), v2: mc.vis.visible(blockAt, eye, [p.x, p.y, p.z], 'step') })
        }
      }
      rows.sort((a, b) => a.dist - b.dist)
      const near = rows[0]
      fs.appendFileSync(outCsv, [seed, band.name, i, j, 1, spot.x, spot.y, spot.z, spot.under, loaded ? 1 : 0,
        rows.filter(r => r.type === 'diamond_ore').length, rows.filter(r => r.type !== 'diamond_ore').length, rows.length,
        rows.filter(r => r.v).length, rows.filter(r => r.v2).length,
        near ? near.type : '', near ? near.dist.toFixed(2) : '', near ? (near.v ? 1 : 0) : '', near ? (near.v2 ? 1 : 0) : '', blockAt.unknownCount()].join(',') + '\n')
      if (rows.length) fs.appendFileSync(detailCsv, rows.map(r => [seed, band.name, spot.x, spot.y, spot.z, r.type, r.p.x, r.p.y, r.p.z, r.dist.toFixed(2), r.v ? 1 : 0, r.v2 ? 1 : 0].join(',')).join('\n') + '\n')
      count[band.name] = (count[band.name] || 0) + 1
      log(`[世界${seed} ${band.name} ${count[band.name]}/${perBand}] (${spot.x},${spot.y},${spot.z}) 足元=${spot.under} 32マス以内のダイヤ=${rows.length} 見えた=${rows.filter(r => r.v).length}${near ? ' いちばん近い物=' + (near.v ? '見えた' : '見えない') + ' ' + near.dist.toFixed(1) + 'マス' : ''}${loaded ? '' : ' !読み込み未完'}`)
    }
  }
}

async function main () {
  const pilot = process.argv.includes('--pilot')
  const outDir = process.env.OUT_DIR || __dirname
  const tag = pilot ? 'B_pilot' : 'B_main'
  const log = (s) => { console.log(s); fs.appendFileSync(path.join(outDir, 'B_log.txt'), new Date().toISOString() + ' ' + s + '\n') }
  const seeds = pilot ? [100] : [100, 101, 102, 103, 104]
  const perBand = pilot ? 5 : 40
  let code = 0
  for (const seed of seeds) {
    const t0 = Date.now()
    log(`世界${seed}：サーバーを起動します（初回は世界を作るので数分）`)
    const ctl = await mc.startServer({ name: 'ep25_B_s' + seed, seed, port: 25571, viewDistance: 5 })
    try {
      const bot = await mc.makeBot({ port: ctl.port, username: NAME, voyagerPlugins: false })
      ctl.gamemode(NAME, 'spectator')
      ctl.cmd('gamerule doDaylightCycle false'); ctl.cmd('gamerule doMobSpawning false')
      await sleep(3000)
      const sp = bot.entity.position
      const originFile = path.join(outDir, tag + '_origin.csv')
      let origin = null
      if (fs.existsSync(originFile)) for (const l of fs.readFileSync(originFile, 'utf8').split('\n')) { const c = l.split(','); if (c[0] === String(seed)) origin = [Number(c[1]), Number(c[2])] }
      if (!origin) { origin = [Math.round(sp.x / 16) * 16, Math.round(sp.z / 16) * 16]; fs.appendFileSync(originFile, [seed, origin[0], origin[1]].join(',') + '\n') }
      log(`世界${seed}：版=${bot.version} 基準の位置=${origin}`)
      await runB({ ctl, bot, seed, origin, perBand, outCsv: path.join(outDir, tag + '.csv'), detailCsv: path.join(outDir, tag + '_ores.csv'), log })
      bot.quit()
      log(`世界${seed}：終わり（${((Date.now() - t0) / 60000).toFixed(1)}分）`)
    } catch (e) { code = 1; log('止まりました: ' + (e && e.stack)) } finally { await ctl.stop() }
    if (code) break
  }
  process.exit(code)
}
if (require.main === module) main()
module.exports = { runB, findSpot, columns, BANDS }
