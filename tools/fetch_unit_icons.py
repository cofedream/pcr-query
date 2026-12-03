# -*- coding: utf-8 -*-
"""批量补齐 HoshinoBot 的角色头像缓存（「详细查询图」依赖）。

HoshinoBot 的 priconne.chara 只在本地缺少头像时才去
https://redive.estertion.win/icon/unit/{unit_id}.webp 下载，且超时只有 5 秒、
失败后不会自动重试。该站偶尔 404 / 握手超时，于是每次查询都重新下载、
最终 fallback 到 icon_unit_100031.png，而这张占位图在该站上已不存在(404)。
本插件会把这变成灰色「?」占位（不会让查询失败），但预抓一次能少等很多次下载。

本脚本从该站的目录索引一次性把头像抓到
    <HoshinoBot>/res/img/priconne/unit/icon_unit_{unit_id}.png
已存在的不重复下载，失败自动重试。

用法（在 HoshinoBot 根目录下，用运行 bot 的同一个用户执行）:
    python tools/fetch_unit_icons.py                # 全量补齐
    python tools/fetch_unit_icons.py --limit 5      # 先试下 5 张
    python tools/fetch_unit_icons.py --out /tmp/x    # 指定输出目录
"""
import argparse
import io
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

INDEX_URL = 'https://redive.estertion.win/icon/unit/'
UA = 'Mozilla/5.0 (compatible; pcr-query-icon-fetcher)'


def http_get(url, timeout):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as rsp:
        return rsp.read()


def list_unit_icons(timeout, retry):
    last = None
    for i in range(retry):
        try:
            html = http_get(INDEX_URL, timeout).decode('utf-8', 'ignore')
            ids = sorted(set(re.findall(r'href="(\d{6})\.webp"', html)))
            if ids:
                return ids
            last = RuntimeError('目录索引为空')
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise SystemExit(f'无法获取目录索引 {INDEX_URL}: {last}')


def fetch_one(unit_id, out_dir, timeout, retry):
    from pathlib import Path
    dst = Path(out_dir) / f'icon_unit_{unit_id}.png'
    if dst.exists() and dst.stat().st_size > 0:
        return 'skip', unit_id
    url = f'{INDEX_URL}{unit_id}.webp'
    for i in range(retry):
        try:
            raw = http_get(url, timeout)
            img = Image.open(io.BytesIO(raw)).convert('RGBA')
            img.save(dst)
            return 'ok', unit_id
        except Exception as e:  # noqa: BLE001
            if i == retry - 1:
                return f'fail {type(e).__name__}', unit_id
            time.sleep(1.5 * (i + 1))
    return 'fail', unit_id


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='res/img/priconne/unit',
                    help='输出目录，默认相对当前目录 res/img/priconne/unit')
    ap.add_argument('--threads', type=int, default=8)
    ap.add_argument('--timeout', type=float, default=20, help='单次请求超时（秒）')
    ap.add_argument('--retry', type=int, default=3)
    ap.add_argument('--limit', type=int, default=0, help='只处理前 N 张，用于试跑')
    args = ap.parse_args()

    from pathlib import Path
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ids = list_unit_icons(args.timeout, args.retry)
    if args.limit:
        ids = ids[:args.limit]
    print(f'索引共 {len(ids)} 张头像，输出目录: {out.resolve()}')

    stats = {'ok': 0, 'skip': 0, 'fail': 0}
    failed = []
    with ThreadPoolExecutor(max_workers=args.threads) as pool:
        for n, (result, unit_id) in enumerate(
                pool.map(lambda u: fetch_one(u, out, args.timeout, args.retry), ids), 1):
            key = 'ok' if result == 'ok' else ('skip' if result == 'skip' else 'fail')
            stats[key] += 1
            if key == 'fail':
                failed.append((unit_id, result))
            if n % 100 == 0 or n == len(ids):
                print(f'进度 {n}/{len(ids)}  新增 {stats["ok"]}  跳过 {stats["skip"]}  失败 {stats["fail"]}')

    if failed:
        print('失败清单（可重跑本脚本补齐）:')
        for unit_id, why in failed[:50]:
            print(f'  {unit_id}  {why}')
        if len(failed) > 50:
            print(f'  ... 其余 {len(failed) - 50} 条省略')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
