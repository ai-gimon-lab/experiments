#!/bin/bash
# 片づけ：WSL の中に作った物を消す（Java は残す。消すなら: apt-get remove openjdk-17-jre-headless）
read -r -p "/opt/ai-jikken/minecraft を消します。よければ yes: " A
[ "$A" = "yes" ] && rm -rf /opt/ai-jikken/minecraft && echo "消しました" || echo "何もしていません"
