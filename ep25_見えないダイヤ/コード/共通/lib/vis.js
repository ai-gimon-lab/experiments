// 「見えるか」の判定。2通りの書き方で数える（検算用）。
// blockAt(x,y,z) -> { name, boundingBox, transparent } か null を返す関数を受け取る。
'use strict'

function occludes (b) {
  // 遮る物：立方体として当たり判定があり、透けないブロック（ガラス・水・葉などは遮らない＝甘い側）
  return !!b && b.boundingBox === 'block' && !b.transparent
}

// 鉱石1個につき、6面 × (中心 + 四隅寄り4点) = 30点
function samplePoints (bx, by, bz) {
  const pts = []
  const o = [0.5, 0.2, 0.8]
  const inFace = [[o[0], o[0]], [o[1], o[1]], [o[1], o[2]], [o[2], o[1]], [o[2], o[2]]]
  for (let axis = 0; axis < 3; axis++) {
    for (const side of [0, 1]) {
      for (const [u, v] of inFace) {
        const p = [0, 0, 0]
        p[axis] = side
        p[(axis + 1) % 3] = u
        p[(axis + 2) % 3] = v
        pts.push([bx + p[0], by + p[1], bz + p[2]])
      }
    }
  }
  return pts
}

// 書き方1：マス目を順にたどる（DDA）
function rayClearDDA (blockAt, eye, p, target) {
  const d = [p[0] - eye[0], p[1] - eye[1], p[2] - eye[2]]
  const len = Math.hypot(d[0], d[1], d[2])
  if (len < 1e-9) return true
  const dir = d.map(v => v / len)
  const cell = eye.map(Math.floor)
  const step = dir.map(v => (v > 0 ? 1 : v < 0 ? -1 : 0))
  const tMax = [0, 0, 0]; const tDelta = [0, 0, 0]
  for (let i = 0; i < 3; i++) {
    if (step[i] === 0) { tMax[i] = Infinity; tDelta[i] = Infinity } else {
      const next = step[i] > 0 ? cell[i] + 1 : cell[i]
      tMax[i] = (next - eye[i]) / dir[i]
      tDelta[i] = 1 / Math.abs(dir[i])
    }
  }
  let t = 0
  let first = true
  while (t <= len + 1e-9) {
    if (cell[0] === target[0] && cell[1] === target[1] && cell[2] === target[2]) return true
    if (!first && occludes(blockAt(cell[0], cell[1], cell[2]))) return false
    first = false // 目のあるマス自体は数えない
    const i = tMax[0] <= tMax[1] ? (tMax[0] <= tMax[2] ? 0 : 2) : (tMax[1] <= tMax[2] ? 1 : 2)
    t = tMax[i]
    tMax[i] += tDelta[i]
    cell[i] += step[i]
  }
  return true // 面の点まで遮られずに届いた
}

// 書き方2：細かい歩幅で進む（検算）
function rayClearStep (blockAt, eye, p, target) {
  const d = [p[0] - eye[0], p[1] - eye[1], p[2] - eye[2]]
  const len = Math.hypot(d[0], d[1], d[2])
  const n = Math.ceil(len / 0.01)
  const e = eye.map(Math.floor)
  let last = null
  for (let k = 0; k <= n; k++) {
    const s = (k / n) * (len - 1e-6) / len
    const c = [Math.floor(eye[0] + d[0] * s), Math.floor(eye[1] + d[1] * s), Math.floor(eye[2] + d[2] * s)]
    if (last && c[0] === last[0] && c[1] === last[1] && c[2] === last[2]) continue
    last = c
    if (c[0] === target[0] && c[1] === target[1] && c[2] === target[2]) return true
    if (c[0] === e[0] && c[1] === e[1] && c[2] === e[2]) continue
    if (occludes(blockAt(c[0], c[1], c[2]))) return false
  }
  return true
}

// 1本でも届けば「見えた」
function visible (blockAt, eye, target, impl) {
  const f = impl === 'step' ? rayClearStep : rayClearDDA
  for (const p of samplePoints(target[0], target[1], target[2])) {
    if (f(blockAt, eye, p, target)) return true
  }
  return false
}

module.exports = { occludes, samplePoints, rayClearDDA, rayClearStep, visible }
