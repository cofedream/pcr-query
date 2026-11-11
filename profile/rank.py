# -*- coding: utf-8 -*-
'''公主骑士经验 -> 公主骑士 RANK 换算。

数据来源：随模块一起迁入的 rank_exp.csv（解析自解包数据，第 1 行是表头的
哈希值，第 2 行起是 rank,exp，第 1 级为 0 经验）。台服最新上限 621 级；
国服若上限不同，替换 csv 即可，代码无需改动。

只依赖标准库（csv / os）：本模块要被 pytest 直接跑，不 import hoshino。
'''
import csv
import os

# 经验表只读一次：文件没变（mtime 没变）就一直用上次解析出来的两列。
# 部署侧换表不用重启 bot，改完 csv 的第一次查询就会生效。
_cache = None
_cache_mtime = 0.0

_EXP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         'rank_exp.csv')


def _load() -> tuple:
    '''读经验表 -> (升序经验列, 对应 rank 列)；按文件 mtime 缓存。'''
    global _cache, _cache_mtime

    mtime = os.path.getmtime(_EXP_FILE)
    if _cache is not None and mtime <= _cache_mtime:
        return _cache

    ranks, exps = [], []
    with open(_EXP_FILE, encoding='utf-8') as fp:
        reader = csv.reader(fp)
        next(reader, None)  # 第 1 行是表头哈希值
        for row in reader:
            if len(row) < 2:
                continue
            try:
                rank, exp = int(row[0]), int(row[1])
            except ValueError:
                # 列名行（如果存在）会在这里被跳过
                continue
            ranks.append(rank)
            exps.append(exp)

    pairs = sorted(zip(exps, ranks))
    _cache = ([exp for exp, _ in pairs], [rank for _, rank in pairs])
    _cache_mtime = mtime
    return _cache


def query_knight_exp_rank(target_value: int) -> int:
    '''按累计经验反查公主骑士 RANK，超出表范围时取表内最大/最小值。

    None / 非数字一律当 0 经验处理（即第 1 级）：这是排版里的一句数字，
    不该因为它把整次查询挂掉。
    '''
    exps, ranks = _load()
    if not exps:
        return 0

    try:
        target_value = int(target_value or 0)
    except (TypeError, ValueError):
        target_value = 0

    if target_value <= exps[0]:
        return ranks[0]
    if target_value >= exps[-1]:
        return ranks[-1]

    # 二分：找最后一个 exp <= target_value 的档位
    lo, hi = 0, len(exps) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if exps[mid] <= target_value:
            lo = mid
        else:
            hi = mid - 1
    return ranks[lo]
