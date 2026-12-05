#!/bin/bash
# マイクラ実験の共通環境を WSL(Ubuntu) の中に作る。何度実行してもよい（済みの物は飛ばす）。
# 使い方: bash setup.sh [マイクラの版。省略すると 1.19]
VER="${1:-1.19}"
BASE=/opt/ai-jikken/minecraft
HERE="$(cd "$(dirname "$0")" && pwd)"
LOG="$HERE/setup_result.txt"
: > "$LOG"
say() { echo "$@" | tee -a "$LOG"; }
fail() { say "【失敗】$1"; say "setup_result.txt を残したまま、チャットで「失敗」と伝えてください。"; exit 1; }

say "===== マイクラ実験の共通環境（版 $VER）$(date '+%F %T') ====="
say "$(. /etc/os-release; echo "$PRETTY_NAME") / $(uname -r)"
mkdir -p "$BASE/servers/$VER" "$BASE/worlds" "$BASE/bot" || fail "フォルダを作れません"

# 1. Java 17 以上
jmajor() { java -version 2>&1 | head -1 | sed -E 's/.*version "([0-9]+).*/\1/'; }
if ! command -v java >/dev/null || [ "$(jmajor)" -lt 17 ] 2>/dev/null; then
  say "[1/6] Java 17 を入れます（数分）"
  apt-get update -y >>"$LOG" 2>&1
  DEBIAN_FRONTEND=noninteractive apt-get install -y openjdk-17-jre-headless curl ca-certificates xz-utils python3 >>"$LOG" 2>&1 || fail "Java を入れられません"
else
  command -v curl >/dev/null && command -v xz >/dev/null && command -v python3 >/dev/null || { apt-get update -y >>"$LOG" 2>&1; DEBIAN_FRONTEND=noninteractive apt-get install -y curl ca-certificates xz-utils python3 >>"$LOG" 2>&1; }
fi
say "[1/6] Java: $(java -version 2>&1 | head -1)"
[ "$(jmajor)" -ge 17 ] 2>/dev/null || fail "Java が 17 未満です"

# 2. Node.js 18 以上（無ければ公式の配布物を BASE に置く。システムは触らない）
export PATH="$BASE/node/bin:$PATH"
nmajor() { node -v 2>/dev/null | sed -E 's/v([0-9]+).*/\1/'; }
if ! command -v node >/dev/null || [ "$(nmajor)" -lt 18 ] 2>/dev/null; then
  NV=v20.18.1
  say "[2/6] Node.js $NV を置きます"
  cd /tmp && curl -fsSLO "https://nodejs.org/dist/$NV/node-$NV-linux-x64.tar.xz" && curl -fsSLO "https://nodejs.org/dist/$NV/SHASUMS256.txt" || fail "Node.js を取れません"
  grep " node-$NV-linux-x64.tar.xz\$" SHASUMS256.txt | sha256sum -c - >>"$LOG" 2>&1 || fail "Node.js の中身が配布元の値と合いません"
  rm -rf "$BASE/node" && mkdir -p "$BASE/node" && tar -xJf "node-$NV-linux-x64.tar.xz" -C "$BASE/node" --strip-components=1 || fail "Node.js を展開できません"
fi
say "[2/6] Node.js: $(node -v)"

# 3. 公式サーバー（Mojang の一覧から場所と sha1 を引いて、照合する）
JAR="$BASE/servers/$VER/server.jar"
if [ ! -s "$JAR" ]; then
  say "[3/6] 公式サーバー $VER を取ります"
  INFO=$(python3 - "$VER" <<'PY'
import json,sys,urllib.request
ver=sys.argv[1]
m=json.load(urllib.request.urlopen("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json",timeout=60))
u=[v["url"] for v in m["versions"] if v["id"]==ver]
if not u: sys.exit("no such version")
d=json.load(urllib.request.urlopen(u[0],timeout=60))["downloads"]["server"]
print(d["url"],d["sha1"])
PY
) || fail "版 $VER の情報を取れません"
  URL=$(echo "$INFO" | cut -d' ' -f1); SHA=$(echo "$INFO" | cut -d' ' -f2)
  curl -fsSL -o "$JAR.tmp" "$URL" || fail "サーバーを取れません"
  echo "$SHA  $JAR.tmp" | sha1sum -c - >>"$LOG" 2>&1 || fail "サーバーの中身が Mojang の値と合いません"
  mv "$JAR.tmp" "$JAR"; echo "$URL $SHA" > "$BASE/servers/$VER/source.txt"
fi
say "[3/6] サーバー: $JAR ($(stat -c %s "$JAR") バイト) sha1=$(sha1sum "$JAR" | cut -c1-12)…"

# 4. 利用規約（EULA）。同意はご本人の入力で
if ! grep -q '^eula=true' "$BASE/eula.txt" 2>/dev/null; then
  echo
  echo "Minecraft のサーバーを動かすには、Mojang/Microsoft の利用規約（EULA）への同意が必要です。"
  echo "  https://aka.ms/MinecraftEULA"
  read -r -p "読んで同意する場合は yes と入力して Enter: " ANS
  [ "$ANS" = "yes" ] || fail "利用規約に同意されなかったので、ここで止めます（同意するときは、もう一度 0_setup.bat を）"
  printf '# 同意: %s（0_setup.bat で本人が入力）\neula=true\n' "$(date '+%F %T')" > "$BASE/eula.txt"
fi
say "[4/6] 利用規約: 同意済み"

# 5. ボットの部品（Voyager@55e45a8 と同じ組み合わせ）
if [ ! -d "$BASE/bot/node_modules/mineflayer" ] || ! cmp -s "$HERE/bot/package.json" "$BASE/bot/package.json" || [ ! -s "$BASE/bot/mineflayer-collectblock/lib/index.js" ]; then
  say "[5/6] ボットの部品を入れます（数分）"
  cp "$HERE/bot/package.json" "$BASE/bot/package.json"
  rm -rf "$BASE/bot/mineflayer-collectblock" && cp -r "$HERE/voyager_55e45a8/mineflayer-collectblock" "$BASE/bot/mineflayer-collectblock"
  (cd "$BASE/bot" && npm install --no-audit --no-fund >>"$LOG" 2>&1) || fail "npm install に失敗"
  (cd "$BASE/bot/mineflayer-collectblock" && ../node_modules/.bin/tsc >>"$LOG" 2>&1; true)
  [ -s "$BASE/bot/mineflayer-collectblock/lib/index.js" ] || fail "collectblock を組み立てられません"
fi
say "[5/6] 部品: mineflayer $(node -p "require('$BASE/bot/node_modules/mineflayer/package.json').version") / minecraft-protocol $(node -p "require('$BASE/bot/node_modules/minecraft-protocol/package.json').version") / pathfinder $(node -p "require('$BASE/bot/node_modules/mineflayer-pathfinder/package.json').version")"

# 6. 動作確認（平らな世界を立てて、ボットが入り、ブロックを1つ置いて読む）
say "[6/6] 動作確認（1〜2分）"
node "$HERE/lib/smoke.js" "$VER" 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = "0" ] || fail "動作確認で止まりました"
say "===== できました。チャットで「できた」と伝えてください ====="
