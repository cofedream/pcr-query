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


class ClanApiError(Exception):
    '''接口/网络错误。code == -101 表示 SESSDATA 失效。'''

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(f'code={code} message={message}')


def sign(params: dict) -> dict:
    '''按工具箱前端的规则签名：键升序、值不编码、md5(querystring + secret)。

    空值（None / ''）不参与签名也不发送；ts 是毫秒。
    '''
    p = {k: v for k, v in params.items() if v not in (None, '')}
    p.update(ts=int(time.time() * 1000), nonce=uuid.uuid4().hex, appkey=APPKEY)
    raw = '&'.join(f'{k}={p[k]}' for k in sorted(p, key=str))
    p['sign'] = hashlib.md5((raw + '&secret=' + SECRET).encode()).hexdigest()
    return p


def get(path: str, sessdata: str, **params) -> dict:
    '''发一次签名请求，返回整个响应体；code != 0 时抛 ClanApiError。

    异常信息里不会带上 SESSDATA（它在 Cookie 头里，本来也不进 URL）。
    '''
    query = urllib.parse.urlencode(sign(params))
    headers = {
        'User-Agent': UA,
        'Referer': 'https://game.bilibili.com/tool/pcr/',
        'Origin': 'https://game.bilibili.com',
        'Accept': 'application/json, text/plain, */*',
        # 必须 URL 编码：原值里的 , 和 * 会被服务端当成无效凭据
        'Cookie': 'SESSDATA=' + urllib.parse.quote(sessdata, safe=''),
    }
    try:
        resp = requests.get(BASE + path + '?' + query, headers=headers,
                            timeout=TIMEOUT)
        resp.raise_for_status()
        body = resp.json()
    except requests.RequestException as e:
        raise ClanApiError(-1, f'网络请求失败：{type(e).__name__}') from e
    except ValueError as e:
        raise ClanApiError(-1, f'响应不是合法 JSON：{type(e).__name__}') from e

    if not isinstance(body, dict):
        raise ClanApiError(-1, '响应结构异常')
    if body.get('code') != 0:
        raise ClanApiError(body.get('code'), body.get('message'))
    return body


def _data(path: str, sessdata: str, **params):
    return get(path, sessdata, **params).get('data')


def battle_list(sessdata: str) -> list:
    '''所有会战届次，最新一届在前：[{id: "1093", name: "202610射手座"}, ...]'''
    return _data('/game/player/tools/pcr/clan_battle_list', sessdata) or []


def ranking_times(sessdata: str, battle_id) -> list:
    '''某届的榜单快照时间，倒序（第 0 个最新）。'''
    return _data('/game/player/tools/pcr/clan_battle_ranking_time_range',
                 sessdata, battle_id=str(battle_id)) or []


def ranking_page(sessdata: str, battle_id, ranking_time, page: int) -> dict:
    '''某页榜单：{page, has_next_page, ranking_list: [...]}。'''
    return _data('/game/player/tools/pcr/clan_battle_ranking', sessdata,
                 page=page, battle_id=str(battle_id),
                 ranking_time=ranking_time) or {}


def search_clan_by_name(sessdata: str, name: str) -> list:
    '''官方精确全名搜索（做不了片段搜索，仅作兜底）。'''
    return _data('/game/player/tools/pcr/search_clan', sessdata, name=name) or []


def search_clan_by_rank(sessdata: str, rank) -> list:
    '''官方按名次搜索，返回的是更新的最终成绩（比 05:00 快照略新）。'''
    return _data('/game/player/tools/pcr/search_clan', sessdata,
                 rank=int(rank)) or []
