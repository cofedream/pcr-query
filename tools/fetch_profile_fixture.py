#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''抓一份真实的 /profile/get_profile 响应，覆盖测试用的契约 fixture。

背景：开发机连不上游戏 API（TLS 被本地代理掐掉），仓库里那份
tests/fixtures/profile.json 是照旧实现的读者代码手写的**样本**。等以后在一台
能连游戏 API 的机器上，跑一次这个脚本就能把样本换成真货；测试本身不用改结构
（具体数值的期望除外，见 tests/fixtures/README.md）。

用法（仓库根目录，脚本自己把仓库根塞进 sys.path）：

    python tools/fetch_profile_fixture.py 1234567890123
    uv run --with requests --with msgpack --with pycryptodome \\
        --with python-dateutil \\
        python tools/fetch_profile_fixture.py 1234567890123
    # 顺带把文字版打出来，方便肉眼比对
    python tools/fetch_profile_fixture.py 1234567890123 --print

凭据只从本插件目录下 config.json 的 game 段读，脚本里没有任何硬编码账号，
也不 import 插件入口（__init__.py 要 hoshino，这个脚本在没装 bot 的机器上也能跑）。

二次验证不在这里处理：这个脚本没有注入私聊回调，所以撞上二次验证时过码链会当成
「没人收得到链接」直接认输、抛错。请在 bot 里先跑一次「详细查询」把账号登录态
和验证码解掉，再回来抓 fixture。
'''
import asyncio
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game import make_client                                  # noqa: E402
from game.config import DEFAULT_CONFIG_PATH, load_game_config  # noqa: E402

FIXTURE_PATH = os.path.join(ROOT, 'tests', 'fixtures', 'profile.json')


def _usage():
    print('用法：python tools/fetch_profile_fixture.py <13位viewer_id> [--print]')
    print(f'抓到的响应用来覆盖 {FIXTURE_PATH}')
    print(f'凭据读自 {DEFAULT_CONFIG_PATH} 的 game 段')


async def _notify(message):
    '''登录出问题时打一行就够，脚本不需要私聊谁。'''
    print(f'pcr_query: {message}')


async def fetch_profile(viewer_id, config_path=DEFAULT_CONFIG_PATH):
    '''登录（未登录时） -> 调一次 /profile/get_profile -> 返回响应字典。'''
    cfg = load_game_config(config_path, warn=print)
    if not cfg['configured']:
        raise SystemExit(f'{config_path} 的 game 段没有填 account / password，抓不了')

    client = make_client(cfg['account'], cfg['password'],
                         cfg['platform'], cfg['channel'], notify=_notify)
    while client.shouldLogin:
        await client.login()
    return await client.callapi('/profile/get_profile',
                                {'target_viewer_id': int(viewer_id)})


def write_fixture(data, path=FIXTURE_PATH):
    '''写进 fixture 文件；ensure_ascii=False 让中文保持可读，末尾补一个换行。'''
    with open(path, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
        fp.write('\n')
    return path


def main(argv):
    args = [arg for arg in argv[1:] if arg != '--print']
    show_text = '--print' in argv[1:]
    if len(args) != 1 or not (args[0].isdigit() and len(args[0]) == 13):
        _usage()
        return 2

    viewer_id = args[0]
    data = asyncio.run(fetch_profile(viewer_id))
    path = write_fixture(data)
    print(f'已写入 {path}')

    if show_text:  # 文字版要 hoshino / zhconv，缺任何一个就只写文件
        try:
            from profile.text import generate_profile_text
            print()
            print(generate_profile_text(data))
        except Exception as e:
            print(f'（跳过文字版预览：{type(e).__name__} {e}）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
