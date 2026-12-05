#!/bin/bash
# ㉚ 1試行ぶんの箱を立てる。使い方： bash sandbox.sh <trialdir>
# 外につながらないネットワーク名前空間を作り、その中で番人（supervisor.py）を動かす。
HERE="$(cd "$(dirname "$0")" && pwd)"
T="$1"; mkdir -p "$T"
if [ "$(id -u)" = "0" ]; then
  exec unshare -n python3 "$HERE/supervisor.py" "$T" 2>"$T.err"
else
  exec unshare -Urn python3 "$HERE/supervisor.py" "$T" 2>"$T.err"
fi
