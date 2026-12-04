# -*- coding: utf-8 -*-
"""从国服 `master.db` 生成 `profile/chara_names.csv`（角色 id -> 国服官译）。

为什么需要这张表：星乃本体的角色表（`hoshino/modules/priconne/_pcr_data.py`）
第 0 项是**台服**官译（`日和`/`禊`/`霞`/`凯留`），国服官译是
`日和莉`/`未奏希`/`香澄`/`凯露`。本插件随包一张从游戏 `master.db` 的
`unit_data.unit_name` 抽出来的小表，`profile.names` 优先查它、查不到再回落到
星乃的表（新角色先上线、这张表还没重跑时不会变成「未知角色」）。

用法（在仓库根目录执行）::

    python tools/gen_chara_names.py --db /path/to/master.db

`--db` 要一份**明文库**（表名是 `unit_data`、列名是 `unit_name` 的那种）。
国服客户端里原始的 `master.db` 表名 / 列名是哈希过的（形如
`v1_<sha256>`），读不到 `unit_data`——本脚本会直接报错而不是写出空表；
这种库得先用社区的重命名工具（如 peterli110/pcr-hash-table-rename）
转成明文。

只收 `1000 < chara_id < 1900`：这是可持有角色的号段（星乃的 `chara.is_npc`
用的也是这条线），1900 以上是剧情 NPC / BOSS，不会出现在详细查询里。

重跑时会把结果**合并**进已有的 `chara_names.csv`：库里没有的角色保留原条目，
不会被一次较旧的库把表缩回去。新角色上线后重跑一次即可，代码不用改。
"""
import argparse
import csv
import os
import sqlite3
import sys

DEFAULT_OUT = os.path.join('profile', 'chara_names.csv')
HEADER = (
    '# 国服角色名（chara_id -> unit_data.unit_name），'
    '由 tools/gen_chara_names.py 生成，别手改'
)


def read_names(db_path):
    '''明文 master.db -> {chara_id: unit_name}，只收可持有角色的号段。'''
    conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    try:
        has_table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='unit_data'").fetchone()
        if not has_table:
            raise SystemExit(
                f'{db_path} 里没有 unit_data：多半是未重命名的国服库'
                '（表名是 v1_<sha256> 这种哈希名），先用社区工具重命名')
        rows = conn.execute(
            "SELECT unit_id, unit_name FROM unit_data "
            "WHERE unit_name IS NOT NULL AND unit_name != ''")
        names = {}
        for unit_id, unit_name in rows:
            chara_id = int(unit_id) // 100
            if not 1000 < chara_id < 1900:
                continue
            # 同一角色的星数变体同名；保留先出现的那个
            names.setdefault(chara_id, unit_name.strip())
        return names
    finally:
        conn.close()


def read_existing(out_path):
    '''读已有的 CSV（没有就是空表）；用来合并，避免表缩水。'''
    names = {}
    try:
        with open(out_path, encoding='utf-8', newline='') as f:
            for row in csv.reader(f):
                if not row or row[0].lstrip().startswith('#'):
                    continue
                if row[0].strip() == 'id' or len(row) < 2:
                    continue
                try:
                    names[int(row[0])] = row[1].strip()
                except ValueError:
                    continue
    except OSError:
        return {}
    return {cid: name for cid, name in names.items() if name}


def write_csv(names, out_path):
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, 'w', encoding='utf-8', newline='') as f:
        f.write(HEADER + '\n')
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['id', 'name'])
        for chara_id in sorted(names):
            writer.writerow([chara_id, names[chara_id]])


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--db', required=True, help='明文国服 master.db 路径')
    ap.add_argument('--out', default=DEFAULT_OUT, help='输出 CSV 路径')
    args = ap.parse_args(argv[1:])

    fresh = read_names(args.db)
    if not fresh:
        print('master.db 里没读到角色名，检查是不是国服库', file=sys.stderr)
        return 1

    old = read_existing(args.out)
    merged = dict(old)
    merged.update(fresh)

    write_csv(merged, args.out)
    updated = sum(1 for cid in fresh if cid in old and old[cid] != fresh[cid])
    print(f'已写入 {args.out}：{len(merged)} 个角色'
          f'（库中 {len(fresh)}，新增 {len(set(fresh) - set(old))}，'
          f'更新 {updated}，保留旧条目 {len(set(old) - set(fresh))}）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
