#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查看定时任务状态(中文输出, 兼容中英文字段名)"""
import subprocess

r = subprocess.run(
    ['schtasks', '/Query', '/TN', 'JobMarketInsight', '/V', '/FO', 'LIST'],
    capture_output=True
)
text = r.stdout.decode('gbk', errors='replace')

lines = {}
for line in text.splitlines():
    if ':' in line:
        k, v = line.split(':', 1)
        lines[k.strip()] = v.strip()

# 兼容中文/英文字段名
def pick(*keys):
    for k in keys:
        if k in lines and lines[k]:
            return lines[k]
    return ''

task_name = pick('TaskName', '任务名')
state_raw = pick('Status', '模式', '计划任务状态')
state_map = {'Ready': '已启用', 'Running': '运行中', 'Disabled': '已禁用',
             '就绪': '已启用', '已启用': '已启用'}
state = state_map.get(state_raw, state_raw)
last_run = pick('Last Run Time', '上次运行时间')
last_result_raw = pick('Last Result', '上次结果')
last_result = '成功(0)' if last_result_raw == '0' else last_result_raw
next_run = pick('Next Run Time', '下次运行时间')

print(f'任务名:       {task_name.strip(chr(92))}')
print(f'计划任务状态: {state}')
print(f'上次运行时间: {last_run}')
print(f'上次结果:     {last_result}')
print(f'下次运行时间: {next_run}')
