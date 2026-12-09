#!/usr/bin/env python3
"""실크 정리 한 번에: 준비(41) → 실크층 스냅샷 → 자리 찾기(silk_place.py) → 적용(42).

사용법: python3 silk_run.py
글자 목록(TEXTS)과 silk_place.py의 FIXED 시작 위치는 보드마다 고친다.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "..", "..", "skills", "easyeda-circuit-workflow", "scripts")
sys.path.insert(0, SKILL)
from eda_exec import execute  # noqa: E402

# 크기를 잴 글자 (작은 부품 Designator + 모듈·보드 표시)
TEXTS = ["C1", "C2", "C3", "D1", "R1", "R2", "SW1", "SW2", "OLED1 0.96\" OLED", "U3 TP4056 USB-C", "MIC1",
         "J1 BAT", "+", "-", "U1 ESP32-C3 SuperMini", "M1 MAX98357A", "AI ChatBot v1"]


def run_js(name, key, value):
    code = open(os.path.join(HERE, name)).read().replace(key, json.dumps(value))
    r = execute(code)
    if not r.get("success"):
        sys.exit(str(r)[:500])
    return r


prep = run_js("41_silk_prep.js", "__TEXTS__", TEXTS)
json.dump(prep, open(os.path.join(HERE, "silk_prep.json"), "w"))
top, bot = os.path.join(HERE, "silk_top.png"), os.path.join(HERE, "silk_bot.png")
for path, layers in ((top, "3,11"), (bot, "4,11")):
    subprocess.run([sys.executable, os.path.join(SKILL, "pcb_snap.py"), path, layers], check=True, cwd=SKILL)
subprocess.run([sys.executable, os.path.join(HERE, "silk_place.py"), top, bot], check=True)
items = json.load(open(os.path.join(HERE, "silk_out.json")))
print(run_js("42_silk_apply.js", "__ITEMS__", items)["result"], "개 적용")
