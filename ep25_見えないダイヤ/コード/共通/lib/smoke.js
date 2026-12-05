// 動作確認：平らな世界を立て、ボットが入り、ブロックを1つ置いて読めるか
'use strict'
const mc = require('./mcenv.js')
;(async () => {
  const version = process.argv[2] || '1.19'
  const ctl = await mc.startServer({ name: 'smoke_' + version, version, flat: true, port: 25569 })
  let ok = false
  try {
    const bot = await mc.makeBot({ port: ctl.port, version })
    const Vec3 = mc.req('vec3')
    await mc.sleep(2000)
    const p = bot.entity.position.floored()
    ctl.setBlock(p.x + 2, p.y, p.z, 'diamond_ore')
    await mc.sleep(1500)
    const b = bot.blockAt(new Vec3(p.x + 2, p.y, p.z))
    const found = bot.findBlocks({ matching: [bot.mcData.blocksByName.diamond_ore.id], maxDistance: 32, count: 10 })
    console.log(`  ボット: 版=${bot.version} 位置=${p} 置いたブロック=${b && b.name} 道具と同じ探し方で見つかった数=${found.length}`)
    ok = !!b && b.name === 'diamond_ore' && found.length === 1
    ctl.setBlock(p.x + 2, p.y, p.z, 'air')
    bot.quit()
  } catch (e) { console.log('  例外: ' + (e && e.stack)) } finally { await ctl.stop() }
  console.log(ok ? '  動作確認: OK' : '  動作確認: NG')
  process.exit(ok ? 0 : 1)
})()
