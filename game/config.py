# -*- coding: utf-8 -*-
'''「详细查询」的游戏凭据：读插件 config.json 的 game 段。

为什么单独一个模块：入口 __init__.py 要 import hoshino，pytest 里装不了；
而「配置文件坏了怎么办」恰恰是最需要被测试钉住的一段逻辑，所以它必须待在
一个不依赖 bot 框架、能拿临时文件直接跑的地方。

回退原则（见 spec 的配置一节）：
- 文件缺失 / 不是合法 JSON / 顶层不是对象 / 没有 game 段 / game 不是对象 /
  account 与 password 不是字符串 —— 一律当成「未配置」，只回一条 warning，
  绝不抛异常：配置坏了也不能让插件加载失败。
- account 与 password 都填了才算「已配置」；空串只表示还没填，不算错误。
- platform / channel 可以省，也可以写错，都会回退 2 / 1（写错留一条 warning）。
  platform 是旧 SDK 平台号，pcr_client 不再使用；channel 决定游戏服：
  channel == 1 映射到 B服，其它映射到渠道服（见 game/client.py）。
'''
import json
import os

DEFAULT_PLATFORM = 2  # 旧 SDK 平台号（保留兼容，pcr_client 不再使用）
DEFAULT_CHANNEL = 1   # 1 = B 站官服 -> B服；其它值 -> 渠道服

# 插件目录下的 config.json（game/ 的上一层目录）
DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config.json')


def _as_text(raw, key):
    '''取一个字符串字段；缺省（含 null）当没填，类型不对给出原因。'''
    value = raw.get(key)
    if value is None:
        return '', None
    if not isinstance(value, str):
        return '', f'game.{key} 不是字符串'
    # 账号两端的空白是复制粘贴带进来的，忽略；密码原样用，绝不 strip
    return (value.strip() if key == 'account' else value), None


def _as_int(raw, key, default):
    '''取一个整数字段；缺省按默认值，类型不对回退默认值并给出原因。'''
    value = raw.get(key)
    if value is None:
        return default, None
    # bool 是 int 的子类，true 当 2 用显然不是本意，一律当类型不对
    if isinstance(value, int) and not isinstance(value, bool):
        return value, None
    return default, f'game.{key} 不是整数，回退 {default}'


def load_game_config(path=None, warn=None):
    '''读取 config.json 的 game 段。

    返回 {'account', 'password', 'platform', 'channel', 'configured'}。
    configured 为假时调用方应当直接回「去填配置」，一个请求都不要发。
    warn 是可选回调（入口传 sv.logger.warning），一次读取最多被调用一次。
    '''
    path = path or DEFAULT_CONFIG_PATH
    cfg = {
        'account': '',
        'password': '',
        'platform': DEFAULT_PLATFORM,
        'channel': DEFAULT_CHANNEL,
        'configured': False,
    }

    problem = None
    try:
        with open(path, encoding='utf-8') as fp:
            data = json.load(fp)
    except FileNotFoundError:
        data = None
        problem = f'找不到配置文件 {path}'
    except Exception as e:  # 坏 JSON、读权限、编码不对……都只记一条 warning
        data = None
        problem = f'读取 {path} 失败（{type(e).__name__} {e}）'

    raw = data.get('game') if isinstance(data, dict) else None
    if problem is None:
        if not isinstance(data, dict):
            problem = f'{path} 的顶层不是 JSON 对象'
        elif not isinstance(raw, dict):
            problem = f'{path} 里没有 game 段（或 game 不是对象）'

    if isinstance(raw, dict):
        for key in ('account', 'password'):
            cfg[key], issue = _as_text(raw, key)
            problem = problem or (issue and f'{path} 的 {issue}')
        for key, default in (('platform', DEFAULT_PLATFORM),
                             ('channel', DEFAULT_CHANNEL)):
            cfg[key], issue = _as_int(raw, key, default)
            problem = problem or (issue and f'{path} 的 {issue}')

    cfg['configured'] = bool(cfg['account'] and cfg['password'])

    if problem and warn is not None:
        # 只写错 platform / channel 时仍然是「已配置」，不要说成未配置
        if cfg['configured']:
            warn(problem)
        else:
            warn(f'{problem}；详细查询按未配置处理')
    return cfg
