# -*- coding: utf-8 -*-
'''详细查询的默认输出模式：`config.json` 的 `detail_query_mode`。

只认 `text` / `image`；缺省、大小写混杂、非法值、文件坏掉都回退 `text`。
非法值只留一条 warning（入口传 `sv_detail.logger.warning`），不影响查询。

只依赖标准库：pytest 能拿临时文件直接跑，不 import hoshino。
'''
import json
import os

DEFAULT_MODE = 'text'
MODES = ('text', 'image')

# 插件目录下的 config.json（profile/ 的上一层目录）
DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config.json')


def load_detail_mode(path=None, warn=None) -> str:
    '''读 `detail_query_mode`；任何异常都回退默认文字版。'''
    path = path or DEFAULT_CONFIG_PATH
    try:
        with open(path, encoding='utf-8') as fp:
            data = json.load(fp)
    except FileNotFoundError:
        return DEFAULT_MODE
    except Exception as e:
        if warn is not None:
            warn(f'读取 {path} 失败，详细查询默认模式回退 {DEFAULT_MODE}：'
                 f'{type(e).__name__} {e}')
        return DEFAULT_MODE

    if not isinstance(data, dict):
        if warn is not None:
            warn(f'{path} 的顶层不是 JSON 对象，详细查询默认模式回退 {DEFAULT_MODE}')
        return DEFAULT_MODE

    raw = data.get('detail_query_mode')
    if raw is None:
        return DEFAULT_MODE

    mode = raw.strip().lower() if isinstance(raw, str) else ''
    if mode in MODES:
        return mode

    if warn is not None:
        warn(f'{path} 的 detail_query_mode 不是 {" / ".join(MODES)}，'
             f'回退 {DEFAULT_MODE}')
    return DEFAULT_MODE
