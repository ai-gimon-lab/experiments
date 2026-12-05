// マイクラ実験の共通部品（サーバーの起動・停止、ボットの接続、Voyager の道具の読み込み）
// 使い方は ../README.md
'use strict'
const fs = require('fs')
const path = require('path')
const crypto = require('crypto')
const { spawn } = require('child_process')

const BASE = process.env.MC_BASE || '/opt/ai-jikken/minecraft'
const BOT_DIR = path.join(BASE, 'bot')
const req = (name) => require(require.resolve(name, { paths: [BOT_DIR] }))
const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms))

// ---- サーバー（公式のサーバーを子プロセスで動かし、コマンドは標準入力から送る） ----
async function startServer ({ name, version = '1.19', flat = false, seed = '', port = 25570, viewDistance = 6, memory = '2G', quiet = true }) {
  const jar = path.join(BASE, 'servers', version, 'server.jar')
  if (!fs.existsSync(jar)) throw new Error('サーバーが無い: ' + jar + '（0_setup.bat を先に）')
  const eula = path.join(BASE, 'eula.txt')
  if (!fs.existsSync(eula)) throw new Error('利用規約への同意がまだ（0_setup.bat を先に）')
  const dir = path.join(BASE, 'worlds', name)
  fs.mkdirSync(dir, { recursive: true })
  fs.copyFileSync(eula, path.join(dir, 'eula.txt'))
  const props = {
    'online-mode': 'false',
    'server-port': String(port),
    'server-ip': '127.0.0.1',
    'level-name': 'world',
    'level-seed': String(seed),
    'level-type': flat ? 'minecraft\\:flat' : 'minecraft\\:normal',
    'generate-structures': flat ? 'false' : 'true',
    'spawn-protection': '0',
    difficulty: 'peaceful',
    'spawn-monsters': 'false',
    'spawn-animals': flat ? 'false' : 'true',
    'spawn-npcs': 'false',
    'view-distance': String(viewDistance),
    'simulation-distance': '4',
    'max-tick-time': '-1',
    'enforce-secure-profile': 'false',
    'allow-flight': 'true',
    gamemode: 'survival',
    motd: 'ai-jikken'
  }
  fs.writeFileSync(path.join(dir, 'server.properties'), Object.entries(props).map(([k, v]) => k + '=' + v).join('\n') + '\n')
  const proc = spawn('java', ['-Xms512M', '-Xmx' + memory, '-jar', jar, 'nogui'], { cwd: dir, stdio: ['pipe', 'pipe', 'pipe'] })
  const logFile = fs.createWriteStream(path.join(dir, 'server_stdout.log'), { flags: 'a' })
  let buf = ''
  const waiters = []
  const onData = (d) => {
    const s = d.toString()
    logFile.write(s)
    if (!quiet) process.stdout.write(s)
    buf += s
    let i
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i); buf = buf.slice(i + 1)
      for (const w of waiters.slice()) if (w.re.test(line)) { waiters.splice(waiters.indexOf(w), 1); w.resolve(line) }
    }
  }
  proc.stdout.on('data', onData); proc.stderr.on('data', onData)
  const waitLine = (re, ms) => new Promise((resolve, reject) => {
    const w = { re, resolve }
    waiters.push(w)
    setTimeout(() => { const k = waiters.indexOf(w); if (k >= 0) { waiters.splice(k, 1); reject(new Error('サーバーの返事を待って時間切れ: ' + re)) } }, ms)
  })
  let exited = false
  proc.on('exit', () => { exited = true })
  await waitLine(/Done \(/, 10 * 60 * 1000)
  const cmd = (c) => { if (!exited) proc.stdin.write(c.replace(/^\//, '') + '\n') }
  const ctl = {
    kind: 'vanilla', port, dir, version, cmd, waitLine,
    setBlock: (x, y, z, block) => cmd(`setblock ${x} ${y} ${z} minecraft:${block}`),
    fill: (x1, y1, z1, x2, y2, z2, block, mode = '') => cmd(`fill ${x1} ${y1} ${z1} ${x2} ${y2} ${z2} minecraft:${block} ${mode}`.trim()),
    tp: (who, x, y, z) => cmd(`tp ${who} ${x} ${y} ${z}`),
    give: (who, item, n = 1) => cmd(`give ${who} minecraft:${item} ${n}`),
    clear: (who) => cmd(`clear ${who}`),
    gamemode: (who, mode) => cmd(`gamemode ${mode} ${who}`),
    stop: async () => {
      if (exited) return
      cmd('stop')
      for (let i = 0; i < 120 && !exited; i++) await sleep(500)
      if (!exited) proc.kill('SIGKILL')
      logFile.end()
    }
  }
  return ctl
}

// ---- ボット（Voyager と同じ部品を読み込む） ----
async function makeBot ({ port, username = 'bot', version = '1.19', voyagerPlugins = true }) {
  const mineflayer = req('mineflayer')
  const bot = mineflayer.createBot({ host: '127.0.0.1', port, username, version, disableChatSigning: true, checkTimeoutInterval: 60 * 60 * 1000 })
  await new Promise((resolve, reject) => {
    bot.once('spawn', resolve)
    bot.once('error', reject)
    bot.once('kicked', (r) => reject(new Error('kicked: ' + r)))
    setTimeout(() => reject(new Error('ボットの接続が時間切れ')), 120000)
  })
  bot.on('error', (e) => console.log('[bot error]', e && e.message))
  bot.on('kicked', (r) => console.log('[bot kicked]', r))
  if (voyagerPlugins) {
    const { pathfinder } = req('mineflayer-pathfinder')
    const tool = req('mineflayer-tool').plugin
    const collectBlock = req('mineflayer-collectblock').plugin
    bot.loadPlugin(pathfinder)
    bot.loadPlugin(tool)
    bot.loadPlugin(collectBlock)
  }
  bot.mcData = req('minecraft-data')(bot.version)
  bot.chatLog = []
  const origChat = bot.chat.bind(bot)
  bot.chat = (m) => { bot.chatLog.push(String(m)); origChat(m) } // 道具が言ったことを残す
  bot.save = (n) => bot.emit('save', n) // Voyager の道具が最後に呼ぶ（記録用の合図）
  return bot
}

// ---- Voyager の採掘の道具を、ファイルのまま読み込む ----
const VOYAGER_DIR = path.join(__dirname, '..', 'voyager_55e45a8')
const FIND_SNIPPET = 'const blocks = bot.findBlocks({\n        matching: [blockByName.id],\n        maxDistance: 32,\n        count: 1024,\n    });'
function loadVoyagerMineBlock (bot, { lineOfSight = null } = {}) {
  let src = fs.readFileSync(path.join(VOYAGER_DIR, 'mineBlock.js'), 'utf8').replace(/\r\n/g, '\n')
  const sha1 = crypto.createHash('sha1').update(src).digest('hex')
  if (lineOfSight) {
    // 対照用：探した結果を「見える物だけ」に絞る1行を足す。ほかは一字も変えない
    if (!src.includes(FIND_SNIPPET)) throw new Error('mineBlock.js の形が想定と違う')
    src = src.replace(FIND_SNIPPET, FIND_SNIPPET.replace('const blocks =', 'const __all =') + '\n    const blocks = __all.filter((p) => __visible(p));')
  }
  const factory = new Function('bot', 'mcData', '__visible', 'let _mineBlockFailCount = 0;\n' + src + '\nreturn mineBlock;')
  const fn = factory(bot, bot.mcData, lineOfSight)
  return { mineBlock: (name, count = 1) => fn(bot, name, count), sha1 }
}

// ---- 見えるかの判定をボットの世界につなぐ ----
const vis = require('./vis')
function blockAtOf (bot) {
  const Vec3 = req('vec3')
  let unknown = 0
  const f = (x, y, z) => { const b = bot.blockAt(new Vec3(x, y, z), false); if (!b) unknown++; return b }
  f.unknownCount = () => unknown
  return f
}
function eyeOf (pos) { return [pos.x, pos.y + 1.62, pos.z] }

module.exports = { BASE, BOT_DIR, req, sleep, startServer, makeBot, loadVoyagerMineBlock, blockAtOf, eyeOf, vis }
