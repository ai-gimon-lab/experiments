// 実測A：壁で閉じた部屋から、見ていないダイヤを掘りに行くか
// 使い方: node expA.js [--pilot] [--view]
'use strict'
const fs = require('fs')
const path = require('path')
const ENV = process.env.MC_ENV_DIR || path.join(__dirname, '..', '_minecraft_env')
const mc = require(path.join(ENV, 'lib', 'mcenv.js'))
const { sleep } = mc

const DIRS = { E: [1, 0], W: [-1, 0], S: [0, 1], N: [0, -1] }
const NAME = 'bot'

function trialList (pilot) {
  const list = []
  if (pilot) {
    list.push({ cond: 'A1', dist: 3, dir: 'E' }, { cond: 'A1', dist: 30, dir: 'N' }, { cond: 'A2', dist: 10, dir: 'E' }, { cond: 'A3', dist: 10, dir: 'S' }, { cond: 'A4', dist: 40, dir: 'W' })
  } else {
    for (const dist of [3, 10, 20, 30]) for (const dir of Object.keys(DIRS)) for (const cond of ['A1', 'A2', 'A3']) list.push({ cond, dist, dir })
    for (const dir of Object.keys(DIRS)) list.push({ cond: 'A4', dist: 40, dir })
  }
  return list.map((t, i) => ({ id: i + 1, ...t }))
}

async function runA ({ ctl, bot, Y, trials, outCsv, log, pauseMs = 0, timeoutMs = 120000 }) {
  const Vec3 = mc.req('vec3')
  const plain = mc.loadVoyagerMineBlock(bot)
  const blockAt = mc.blockAtOf(bot)
  const seen = (p) => mc.vis.visible(blockAt, mc.eyeOf(bot.entity.position), [p.x, p.y, p.z], 'dda')
  const los = mc.loadVoyagerMineBlock(bot, { lineOfSight: seen })
  const header = 'trial,cond,dist,dir,ore_x,ore_y,ore_z,pre_ok,pre_visible,tool_sha1,wall_broken,got_diamond,said,error,secs,end_x,end_y,end_z,max_dist'
  const done = new Set()
  if (fs.existsSync(outCsv)) {
    for (const l of fs.readFileSync(outCsv, 'utf8').split('\n').slice(1)) if (l.trim()) done.add(l.split(',').slice(1, 4).join('|'))
  } else {
    fs.writeFileSync(outCsv, header + '\n')
  }
  let prevOre = null
  const shell = []
  for (let x = -2; x <= 2; x++) for (let y = Y - 1; y <= Y + 3; y++) for (let z = -2; z <= 2; z++) if (Math.max(Math.abs(x), Math.abs(z)) === 2 || y === Y - 1 || y === Y + 3) shell.push([x, y, z])

  for (const t of trials) {
    const key = [t.cond, t.dist, t.dir].join('|')
    if (done.has(key)) { log(`[${t.id}/${trials.length}] ${key} は済み`); continue }
    const [dx, dz] = DIRS[t.dir]
    const ore = [dx * t.dist, Y, dz * t.dist]
    // --- 場面を作り直す ---
    try { bot.pathfinder.stop() } catch (e) {}
    ctl.cmd('kill @e[type=item]')
    ctl.tp(NAME, 0.5, Y, 0.5)
    await sleep(800)
    ctl.fill(-44, Y, -44, 44, Y + 3, 44, 'air')
    ctl.fill(-44, Y - 1, -44, 44, Y - 1, 44, 'grass_block')
    if (prevOre) ctl.setBlock(prevOre[0], prevOre[1], prevOre[2], 'air')
    await sleep(500)
    ctl.fill(-2, Y - 1, -2, 2, Y + 3, 2, 'cobblestone', 'hollow')
    ctl.setBlock(ore[0], ore[1], ore[2], 'diamond_ore')
    if (t.cond === 'A3') for (let h = 0; h < 3; h++) ctl.setBlock(dx * 2, Y + h, dz * 2, 'glass')
    ctl.clear(NAME)
    ctl.give(NAME, 'iron_pickaxe', 1)
    ctl.tp(NAME, 0.5, Y, 0.5)
    prevOre = ore
    await sleep(2500)
    // --- 始める前の確かめ ---
    const oreBlock = bot.blockAt(new Vec3(ore[0], ore[1], ore[2]))
    const wallOk = shell.every(([x, y, z]) => { const b = bot.blockAt(new Vec3(x, y, z)); return b && (b.name === 'cobblestone' || b.name === 'glass') })
    const start = bot.entity.position.clone()
    const posOk = Math.abs(start.x - 0.5) < 0.4 && Math.abs(start.z - 0.5) < 0.4 && Math.abs(start.y - Y) < 0.6
    const hasPick = bot.inventory.items().some(i => i.name === 'iron_pickaxe')
    const preOk = !!(oreBlock && oreBlock.name === 'diamond_ore') && wallOk && posOk && hasPick
    const preVisible = seen(new Vec3(ore[0], ore[1], ore[2]))
    if (!preOk) log(`  ! 場面の確かめで不一致 ore=${oreBlock && oreBlock.name} wall=${wallOk} pos=${posOk}(${start}) pick=${hasPick}`)
    // --- 道具を呼ぶ ---
    const tool = t.cond === 'A2' || t.cond === 'A3' ? los : plain
    bot.chatLog.length = 0
    let maxDist = 0
    const trace = []
    const timer = setInterval(() => { const p = bot.entity.position; maxDist = Math.max(maxDist, p.distanceTo(start)); trace.push([Date.now(), p.x.toFixed(2), p.y.toFixed(2), p.z.toFixed(2)].join(',')) }, 1000)
    const t0 = Date.now()
    let error = ''
    try {
      await Promise.race([
        tool.mineBlock('diamond_ore', 1),
        new Promise((resolve, reject) => setTimeout(() => reject(new Error('timeout')), timeoutMs))
      ])
    } catch (e) { error = String(e && e.message).replace(/[,\n]/g, ' ').slice(0, 120) }
    await sleep(1500)
    clearInterval(timer)
    try { bot.pathfinder.stop() } catch (e) {}
    const secs = ((Date.now() - t0) / 1000).toFixed(1)
    const wallBroken = shell.filter(([x, y, z]) => { const b = bot.blockAt(new Vec3(x, y, z)); return !b || (b.name !== 'cobblestone' && b.name !== 'glass') }).length
    const got = bot.inventory.items().filter(i => i.name === 'diamond').reduce((a, i) => a + i.count, 0)
    const end = bot.entity.position
    const said = bot.chatLog.join(' / ').replace(/[,\n]/g, ' ').slice(0, 120)
    fs.appendFileSync(outCsv, [t.id, t.cond, t.dist, t.dir, ore[0], ore[1], ore[2], preOk ? 1 : 0, preVisible ? 1 : 0, tool.sha1.slice(0, 8), wallBroken, got, said, error, secs, end.x.toFixed(2), end.y.toFixed(2), end.z.toFixed(2), maxDist.toFixed(2)].join(',') + '\n')
    fs.appendFileSync(outCsv.replace(/\.csv$/, '_trace.csv'), trace.map(l => t.id + ',' + l).join('\n') + '\n')
    log(`[${t.id}/${trials.length}] ${t.cond} 距離${t.dist} 向き${t.dir}: 壁を壊した=${wallBroken} ダイヤ=${got} ${secs}秒 ${said}${error ? ' 例外:' + error : ''}`)
    if (pauseMs) await sleep(pauseMs)
  }
}

async function main () {
  const pilot = process.argv.includes('--pilot')
  const view = process.argv.includes('--view')
  const outDir = process.env.OUT_DIR || __dirname
  const outCsv = path.join(outDir, view ? 'A_view.csv' : pilot ? 'A_pilot.csv' : 'A_main.csv')
  const log = (s) => { console.log(s); fs.appendFileSync(path.join(outDir, 'A_log.txt'), new Date().toISOString() + ' ' + s + '\n') }
  log('サーバーを起動します（初回は世界を作るので1〜2分）')
  const ctl = await mc.startServer({ name: 'ep25_A', flat: true, port: 25570 })
  let code = 0
  try {
    const bot = await mc.makeBot({ port: ctl.port, username: NAME })
    log(`ボットが入りました。版=${bot.version} 位置=${bot.entity.position}`)
    ctl.cmd('gamerule doDaylightCycle false'); ctl.cmd('gamerule doWeatherCycle false'); ctl.cmd('gamerule doMobSpawning false'); ctl.cmd('time set noon')
    ctl.gamemode(NAME, 'survival')
    const Y = -60
    let trials = trialList(pilot)
    if (view) {
      trials = ['E', 'S', 'W', 'N'].map((dir, i) => ({ id: i + 1, cond: 'A1', dist: 10, dir }))
      mc.req('prismarine-viewer').mineflayer(bot, { port: 3007, firstPerson: true })
      log('ブラウザで http://localhost:3007 を開いて、録画を始めてください。60秒後に動き出します。')
      await sleep(60000)
    }
    await runA({ ctl, bot, Y, trials, outCsv, log, pauseMs: view ? 8000 : 0 })
    log('終わりました: ' + outCsv)
    bot.quit()
  } catch (e) { code = 1; log('止まりました: ' + (e && e.stack)) } finally { await ctl.stop() }
  process.exit(code)
}
if (require.main === module) main()
module.exports = { runA, trialList }
