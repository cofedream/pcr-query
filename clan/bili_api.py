# -*- coding: utf-8 -*-
'''B站《公主连结》工具箱公会榜单接口。

只依赖 requests / 标准库，**不要 import nonebot / hoshino**：
这个模块要能脱离 bot 单独跑（自检、一次性抓取都靠它）。

接口事实（已实测，勿重复调研）：
- clan/search_clan 是名字**前缀**匹配，官方 search_clan 是**精确全名**匹配，
  两者都做不了片段搜索，所以需要本地建表。
- clan_battle_list 的 id 是字符串；ranking_time_range 的 battle_id 是 int，
  比较时统一 str()。
- 榜单快照每天 05:00 一份，25 条/页，空页时 has_next_page 返回 null。

SESSDATA 必须 **URL 编码**后放进 Cookie 头，直接发原值会被判未登录（-101）。
'''
import hashlib
import time
import urllib.parse
import uuid

import requests

BASE = 'https://api.game.bilibili.com'
APPKEY = 'f07288b7ef7645c7a3997baf3d208b62'
SECRET = 'mNnGiylYAFXbY0gPy4Zw2nG+dz1t6TYHENz61fxR3Ic='
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
TIMEOUT = 15


def sign(params: dict) -> dict:
    '''按工具箱前端的规则签名：键升序、值不编码、md5(querystring + secret)。

    空值（None / ''）不参与签名也不发送；ts 是毫秒。
    '''
    p = {k: v for k, v in params.items() if v not in (None, '')}
    p.update(ts=int(time.time() * 1000), nonce=uuid.uuid4().hex, appkey=APPKEY)
    raw = '&'.join(f'{k}={p[k]}' for k in sorted(p, key=str))
    p['sign'] = hashlib.md5((raw + '&secret=' + SECRET).encode()).hexdigest()
    return p
