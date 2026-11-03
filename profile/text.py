# -*- coding: utf-8 -*-
'''详细查询 · 文字版：本 ticket 只出三行（昵称 / 等级 / 战力）。

为什么要单独一个模块：入口 __init__.py 要 import hoshino，pytest 里装不了；
而「接口少给字段时不能炸」恰恰是最需要被测试钉住的一段逻辑，所以排版写成
一个纯函数，放在不依赖 bot 框架的地方。

ticket 03 会把这份文件整份换成完整排版（公会 / 签名 / 看板 / 最后登录 /
区服 / 冒险 / 竞技场 / 支援 / 深域 / 公主骑士 / viewer_id），并给名字解析与
敏感词过滤开出可注入参数。现在别提前铺开：这一版只要证明「数据能到手、
能拼成能读的字」，排版的事留给那一份。

降级规则（整份文件唯一的规矩）：字段缺失 / None / 空串 → 昵称「未知」，
数字类「?」，绝不抛异常。接口加字段、减字段都不该让查询挂掉。
'''
import re

# 昵称里要是有换行，三行的承诺就破了；统一压成单个空格。
_WHITESPACE = re.compile(r'\s+')


def _text(value) -> str:
    '''任意字段 -> 单行字符串：None 当没有，空白压成空格。'''
    if value is None:
        return ''
    return _WHITESPACE.sub(' ', str(value)).strip()


def _field(raw, key, default) -> str:
    '''取一个字段；缺失 / None / 空串都回退 default，免得页面上出现空白。'''
    return _text(raw.get(key)) or default


def generate_profile_text(data) -> str:
    '''/profile/get_profile 的返回 -> 三行文本（昵称 / 等级 / 战力）。

    非 dict（接口抽风返回列表、字符串、None）时给一句可读的说明而不是异常。
    '''
    if not isinstance(data, dict):
        return '查询数据格式异常'

    user_info = data.get('user_info')
    if not isinstance(user_info, dict):
        user_info = {}

    lines = [
        f'昵称：{_field(user_info, "user_name", "未知")}',
        f'等级：{_field(user_info, "team_level", "?")}',
        f'战力：{_field(user_info, "total_power", "?")}',
    ]
    return '\n'.join(lines)
