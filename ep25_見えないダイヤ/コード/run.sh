#!/bin/bash
# 使い方: bash run.sh expA|expB [--pilot|--view]
export PATH="/opt/ai-jikken/minecraft/node/bin:$PATH"
HERE="$(cd "$(dirname "$0")" && pwd)"
export MC_ENV_DIR="$HERE/../_minecraft_env"
export OUT_DIR="$HERE/results"
mkdir -p "$OUT_DIR"
[ -f /opt/ai-jikken/minecraft/eula.txt ] || { echo "先に _minecraft_env の 0_setup.bat を実行してください"; exit 1; }
node "$HERE/$1.js" "${@:2}"
RC=$?
if [ "$1" = "expB" ]; then
  F="$OUT_DIR/B_main.csv"; [ "$2" = "--pilot" ] && F="$OUT_DIR/B_pilot.csv"
  [ -f "$F" ] && node "$HERE/analyzeB.js" "$F"
fi
echo
[ $RC = 0 ] && echo "終わりました。チャットで「できた」と伝えてください。" || echo "途中で止まりました。results フォルダはそのままにして、チャットで「止まった」と伝えてください。"
exit $RC
