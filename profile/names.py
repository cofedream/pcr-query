# -*- coding: utf-8 -*-
'''角色 id -> 国服官译名。

数据是随包的 `chara_names.csv`（由 `tools/gen_chara_names.py` 从游戏
`master.db` 的 `unit_data.unit_name` 生成），本模块只用标准库，pytest 和
「没装 hoshino」的场景都能用。

为什么要这张表：星乃本体的角色表第 0 项是**台服**官译（`日和`/`禊`/`霞`），
国服官译是 `日和莉`/`未奏希`/`香澄`。查不到时（新角色、或部署里把 CSV 删了）
返回 `None`，由 `profile.text.default_name_of` 回落到星乃的表。

与 `rank.py` 一样按文件 mtime 缓存：替换 CSV 后第一次查询就生效，不用重启 bot。
'''
import csv
import os

CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'chara_names.csv')

# 名字表只读一次：文件没变（mtime 没变）就一直用上次解析出来的 dict。
_cache = None
_cache_mtime = 0.0


def _load() -> dict:
    '''读 CSV -> {chara_id: name}；文件缺失 / 行坏掉都只跳过，不抛异常。'''
    global _cache, _cache_mtime

    try:
        mtime = os.path.getmtime(CSV_PATH)
    except OSError:
        _cache = {}
        _cache_mtime = 0.0
        return _cache
    if _cache is not None and mtime <= _cache_mtime:
        return _cache

    table = {}
    with open(CSV_PATH, encoding='utf-8', newline='') as f:
        for row in csv.reader(f):
            if not row or row[0].lstrip().startswith('#'):
                continue
            if row[0].strip() == 'id':
                continue
            if len(row) < 2:
                continue
            name = row[1].strip()
            if not name:
                continue
            try:
                table[int(row[0])] = name
            except ValueError:
                continue

    _cache = table
    _cache_mtime = mtime
    return _cache


def chara_name(chara_id):
    '''国服官译名；不在表里时返回 None。'''
    try:
        chara_id = int(chara_id)
    except (TypeError, ValueError):
        return None
    return _load().get(chara_id)
