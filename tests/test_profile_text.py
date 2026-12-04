# -*- coding: utf-8 -*-
'''profile.text 的行为测试：完整账号详情排版（含深域 / 公主骑士）。

样本是 tests/fixtures/profile.json 那份**契约 fixture**（见同目录 README）：
不是真实账号，只是把旧排版与画图模块真实读到的字段、以及读者要求的形状钉死。

三个可注入参数都在这里显式传桩，所以这份测试不装 hoshino / zhconv：
name_of 拿固定名字，filt 与 name_filt 默认恒等（要验它们生效时再单独传）。
filt 管昵称 / 公会名 / 签名 / 推图进度，name_filt 只管角色名。

时间字段按机器本地时区渲染（接口给的是 unix 时间戳），所以断言只咬格式；
其余每一行都逐字比对。不联网，不 import 插件入口。
'''
import json
import re
from pathlib import Path

import pytest

from profile.text import generate_profile_text

FIXTURE = Path(__file__).parent / 'fixtures' / 'profile.json'

# 桩角色表：键是响应里的网络 id（形如 100131），值随便取，够区分即可
NAMES = {
    100131: '布丁',
    100231: '凯露',
    100331: '可可萝',
    100431: '佩可莉姆',
    100531: '空花',
    100631: '真步',
    100731: '莉莉',
}

TS = re.compile(r'\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}')
DATE = re.compile(r'\d{4}/\d{2}/\d{2}')


def _sample():
    '''每次读一份新的 fixture：用例可以随便改，互不污染。'''
    return json.loads(FIXTURE.read_text(encoding='utf-8'))


def _name_of(raw):
    return NAMES.get(raw, '未知角色')


def _render(data, **kwargs):
    kwargs.setdefault('name_of', _name_of)
    kwargs.setdefault('filt', lambda value: value)
    return generate_profile_text(data, **kwargs)


def _lines(data, **kwargs):
    return _render(data, **kwargs).split('\n')


def _assert_lines(actual, expected):
    '''expected 里的 re.Pattern 按整行正则比对，其余逐字比对。'''
    assert len(actual) == len(expected), actual
    for got, want in zip(actual, expected):
        if isinstance(want, re.Pattern):
            assert want.fullmatch(got), got
        else:
            assert got == want


# ---------------------------------------------------------------------------
# 完整 fixture：段落顺序与文案逐字一致
# ---------------------------------------------------------------------------

def test_full_response_renders_every_section_in_order():
    _assert_lines(_lines(_sample()), [
        '昵称：布丁  Lv203',
        '战力：1234567',
        '公会：807事务所',
        '签名：会战期间请勿私聊',
        '看板角色：布丁',
        re.compile('最后登录：' + TS.pattern),
        '区服：bilibili官方服务器',
        '',
        '【冒险】',
        '主线：N 48-1 / H 46-3 / VH 38-2',
        '露娜塔：1020 阶  EX：25',
        '角色数：187  剧情：41',
        '',
        '【竞技场】',
        re.compile('JJC   第1024场  排名1234  ' + DATE.pattern),
        re.compile('PJJC  第512场  排名567  ' + DATE.pattern),
        '',
        '【支援】',
        '好友1：凯露  Lv200  R25',
        '好友2：可可萝  Lv198  R24',
        '地下城1：佩可莉姆  Lv197  R24',
        '地下城2：空花  Lv196  R23',
        '战  队1：真步  Lv199  R25',
        '战  队2：莉莉  Lv195  R22',
        '',
        '【深域】火 4-7  水 2-1  风 未通关  光 1-10  暗 1-1',
        '公主骑士：经验 53235  RANK 2',
        '',
        'viewer_id：1  234  567  890  123',
    ])


def test_output_has_no_blank_lines_at_the_edges():
    '''排版层只负责段落之间的空行，首尾交给消息层处理，这里也不多留。'''
    body = _render(_sample())

    assert body == body.strip('\r\n')
    assert body.split('\n')[0] == '昵称：布丁  Lv203'
    assert body.split('\n')[-1] == 'viewer_id：1  234  567  890  123'


def test_unknown_fields_do_not_leak_into_the_output():
    data = _sample()
    data['user_info']['something_new'] = 'x'
    data['another_new_field'] = {'nested': True}

    assert _lines(data) == _lines(_sample())


def test_fixture_still_covers_every_field_the_readers_need():
    '''契约：fixture 以后被真实响应覆盖时，这条用例仍然要过。

    它只检查样本本身是否把旧排版与画图模块读到的字段都摆齐了，不关心具体值。
    '''
    data = _sample()

    for key in ('user_info', 'clan_name', 'favorite_unit', 'quest_info',
                'friend_support_units', 'clan_support_units'):
        assert key in data, key

    for key in ('user_name', 'team_level', 'total_power', 'user_comment',
                'last_login_time', 'tower_cleared_floor_num',
                'tower_cleared_ex_quest_count', 'unit_num', 'open_story_num',
                'arena_group', 'arena_rank', 'arena_time',
                'grand_arena_group', 'grand_arena_rank', 'grand_arena_time',
                'viewer_id', 'princess_knight_rank_total_exp'):
        assert key in data['user_info'], key

    quest_info = data['quest_info']
    for key in ('normal_quest', 'hard_quest', 'very_hard_quest'):
        assert len(quest_info[key]) == 3, key
    for talent in quest_info['talent_quest']:
        assert set(talent) == {'talent_id', 'clear_count'}

    for list_name in ('friend_support_units', 'clan_support_units'):
        for item in data[list_name]:
            assert {'position', 'unit_data'} <= set(item), item
            unit = item['unit_data']
            assert {'id', 'unit_level', 'promotion_level'} <= set(unit)


def test_rendered_sections_stay_in_order_for_any_fixture():
    '''换一份数据也该成立的部分：段落顺序与六行支援位。'''
    lines = _lines(_sample())

    sections = [line for line in lines if line.startswith('【')]
    assert sections[:3] == ['【冒险】', '【竞技场】', '【支援】']

    labels = ('好友1', '好友2', '地下城1', '地下城2', '战  队1', '战  队2')
    assert [line.split('：')[0] for line in lines
            if '：' in line and line.split('：')[0] in labels] == list(labels)

    viewer = [line for line in lines if line.startswith('viewer_id：')]
    assert all(re.fullmatch(r'viewer_id：(\d+  )*\d+', line) for line in viewer)


def test_empty_response_keeps_the_skeleton_and_degrades():
    _assert_lines(_lines({}), [
        '昵称：未知  Lv?',
        '战力：?',
        '公会：无',
        '最后登录：未知',
        '区服：bilibili官方服务器',
        '',
        '【冒险】',
        '主线：N 未知 / H 未知 / VH 未知',
        '露娜塔：? 阶  EX：?',
        '角色数：?  剧情：?',
        '',
        '【竞技场】',
        'JJC   第?场  排名?  未知',
        'PJJC  第?场  排名?  未知',
        '',
        '【支援】',
        '好友1：未设置',
        '好友2：未设置',
        '地下城1：未设置',
        '地下城2：未设置',
        '战  队1：未设置',
        '战  队2：未设置',
    ])


def test_user_info_not_a_dict_degrades_instead_of_raising():
    assert _lines({'user_info': '布丁'}) == _lines({})


def test_none_fields_degrade_to_placeholders():
    data = {
        'user_info': {
            'user_name': None, 'team_level': None, 'total_power': None,
            'user_comment': None, 'last_login_time': None,
            'tower_cleared_floor_num': None,
            'tower_cleared_ex_quest_count': None,
            'unit_num': None, 'open_story_num': None,
            'arena_group': None, 'arena_rank': None, 'arena_time': None,
            'grand_arena_group': None, 'grand_arena_rank': None,
            'grand_arena_time': None, 'viewer_id': None,
            'princess_knight_rank_total_exp': None,
        },
        'clan_name': None,
        'favorite_unit': None,
        'quest_info': None,
        'friend_support_units': None,
        'clan_support_units': None,
    }

    assert _lines(data) == _lines({})


def test_non_dict_response_is_reported_not_raised():
    assert generate_profile_text(None) == '查询数据格式异常'


# ---------------------------------------------------------------------------
# 推图进度：三种形状 + 缺字段
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('value, expected', [
    ([48, 1, '48-1'], '48-1'),          # 正常形状：[区, 关, "区-关"]
    (['48', '1', '48-1'], '48-1'),      # 区 / 关 是字符串也无所谓
    (['48'], '48'),                      # 不足三元素 -> 取最后一个
    ([], '未知'),                        # 空列表
    ('48-1', '48-1'),                    # 纯字符串
    (None, '未知'),
])
def test_quest_text_accepts_every_shape(value, expected):
    lines = _lines({'quest_info': {'normal_quest': value}})

    assert f'主线：N {expected} / H 未知 / VH 未知' in lines


# ---------------------------------------------------------------------------
# 支援位：缺项 / 非法位置 / 非字典 / 缺 unit_data
# ---------------------------------------------------------------------------

def test_missing_support_slots_show_not_set():
    lines = _lines({'friend_support_units': [], 'clan_support_units': []})

    assert [line for line in lines if line.startswith('好友1：')] == ['好友1：未设置']


@pytest.mark.parametrize('item', [
    {'unit_data': {'id': 100231}},          # 没有 position
    {'position': None, 'unit_data': {'id': 100231}},
    {'position': 'x', 'unit_data': {'id': 100231}},
    {'position': 9, 'unit_data': {'id': 100231}},   # 位置不在表里
    'not-a-dict',
    None,
])
def test_invalid_support_entry_is_skipped_not_raised(item):
    lines = _lines({'friend_support_units': [item]})

    assert '好友1：未设置' in lines


def test_support_entry_without_unit_data_still_renders_name_and_placeholders():
    lines = _lines({'friend_support_units': [{'position': 1}]})

    assert '好友1：未知角色  Lv?  R?' in lines


def test_duplicate_support_position_keeps_the_first_entry():
    lines = _lines({'friend_support_units': [
        {'position': 1, 'unit_data': {'id': 100231, 'unit_level': 200,
                                      'promotion_level': 25}},
        {'position': 1, 'unit_data': {'id': 100331, 'unit_level': 198,
                                      'promotion_level': 24}},
    ]})

    assert '好友1：凯露  Lv200  R25' in lines


# ---------------------------------------------------------------------------
# 深域：通关次数 -> 区-关
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('clear_count, expected', [
    (0, '未通关'),
    (1, '1-1'),
    (10, '1-10'),
    (11, '2-1'),
    (None, '未通关'),
    ('12', '2-2'),
    ('不是数字', '未通关'),
])
def test_talent_clear_count_becomes_area_quest(clear_count, expected):
    lines = _lines({'quest_info': {'talent_quest': [
        {'talent_id': 1, 'clear_count': clear_count}]}})

    assert f'【深域】火 {expected}' in lines


def test_unknown_talent_id_and_non_dict_entries_are_skipped():
    lines = _lines({'quest_info': {'talent_quest': [
        'not-a-dict',
        {'talent_id': 99, 'clear_count': 3},
        {'talent_id': None, 'clear_count': 3},
    ]}})

    assert '【深域】' not in lines


def test_talent_section_absent_when_nothing_to_report():
    lines = _lines({})

    assert not any(line.startswith('【深域】') for line in lines)
    assert not any(line.startswith('公主骑士：') for line in lines)


def test_knight_section_renders_without_any_talent_progress():
    lines = _lines({'user_info': {'princess_knight_rank_total_exp': 53235}})

    assert lines[-2:] == ['【深域】', '公主骑士：经验 53235  RANK 2']


def test_garbage_knight_exp_is_treated_as_zero_and_reports_nothing():
    '''0 经验与「没打深域」等价：不出一行经验 0，与旧实现的判真一致。'''
    lines = _lines({'user_info': {'princess_knight_rank_total_exp': '不是数字'}})

    assert lines == _lines({})


# ---------------------------------------------------------------------------
# viewer_id：三位一组
# ---------------------------------------------------------------------------

# 13 位 viewer_id 从个位往前每三位一组，首组只剩一位 —— 旧实现就是这个样子
@pytest.mark.parametrize('viewer_id, expected', [
    (1234567890123, '1  234  567  890  123'),
    (1234, '1  234'),
    (123, '123'),
    ('1234567890123', '1  234  567  890  123'),
])
def test_viewer_id_is_grouped_by_three(viewer_id, expected):
    lines = _lines({'user_info': {'viewer_id': viewer_id}})

    assert lines[-1] == f'viewer_id：{expected}'


def test_viewer_id_line_absent_when_missing():
    assert not any(line.startswith('viewer_id：') for line in _lines({}))


# ---------------------------------------------------------------------------
# 注入：名字解析与敏感词过滤都真的用了传入的那一份
# ---------------------------------------------------------------------------

def test_injected_name_of_is_used_for_every_unit():
    lines = _lines(_sample(), name_of=lambda raw: f'角色{raw}')

    assert '看板角色：角色100131' in lines
    assert '好友1：角色100231  Lv200  R25' in lines
    assert '战  队2：角色100731  Lv195  R22' in lines


def test_name_resolver_that_raises_falls_back_to_unknown_unit():
    def boom(raw):
        raise KeyError(raw)

    lines = _lines(_sample(), name_of=boom)

    assert '看板角色：未知角色' in lines
    assert '好友1：未知角色  Lv200  R25' in lines


def test_default_name_resolver_prefers_bundled_cn_names():
    '''默认解析的第一层是随包的国服官译表：不装 hoshino 也能出名字。'''
    from profile.text import default_name_of

    assert default_name_of(100131) == '日和莉'
    assert default_name_of(100401) == '未奏希'
    assert default_name_of(107601) == '可可萝（夏日）'


def test_default_name_resolver_returns_unknown_for_unmapped_ids():
    from profile.text import default_name_of

    assert default_name_of(999901) == '未知角色'
    assert default_name_of('not-an-id') == '未知角色'
    assert default_name_of(None) == '未知角色'


def test_injected_filt_is_applied_to_every_free_text_field():
    lines = _lines(_sample(), filt=lambda value: f'[{value}]')

    assert lines[0] == '昵称：[布丁]  Lv203'
    assert lines[2] == '公会：[807事务所]'
    assert lines[3] == '签名：[会战期间请勿私聊]'
    assert '主线：N [48-1] / H [46-3] / VH [38-2]' in lines


def test_injected_filt_is_not_applied_to_unit_names():
    '''角色名不是用户输入：昵称被包了括号，名字仍然原样。'''
    lines = _lines(_sample(), filt=lambda value: f'[{value}]')

    assert '看板角色：布丁' in lines
    assert '好友1：凯露  Lv200  R25' in lines


def test_injected_name_filt_is_applied_to_unit_names_only():
    lines = _lines(_sample(), name_filt=lambda value: f'<{value}>',
                   filt=lambda value: f'[{value}]')

    assert '看板角色：<布丁>' in lines
    assert '好友1：<凯露>  Lv200  R25' in lines
    assert lines[0] == '昵称：[布丁]  Lv203'


def test_character_names_survive_the_sensitive_word_filter():
    '''回归：hoshino 的敏感词表里有单字「日」，`日和` 曾被吃成 `*和`。

    这里把 filt 换成一个「吃掉每一个日字」的桩，模拟真实词表的行为：
    昵称里的日该被吃，角色名里的日不该被吃。
    '''
    names = {1001: '日和', 1038: '栞', 1107: '碧(插班生)'}
    data = {
        'user_info': {'user_name': '日奈'},
        'favorite_unit': {'id': 100131},
        'friend_support_units': [
            {'position': 1, 'unit_data': {'id': 103801}},
            {'position': 2, 'unit_data': {'id': 110701}},
        ],
    }
    lines = _lines(data, name_of=lambda raw: names[int(str(raw)[:4])],
                   filt=lambda value: value.replace('日', '*'))

    assert lines[0] == '昵称：*奈  Lv?'
    assert '看板角色：日和' in lines
    assert '好友1：栞  Lv?  R?' in lines
    assert '好友2：碧(插班生)  Lv?  R?' in lines


def test_injected_filt_can_blank_a_field_out():
    '''过滤后为空（敏感词整段被吃掉）时按缺失处理，不留空行。'''
    lines = _lines({'user_info': {'user_name': '布丁', 'user_comment': '布丁'}},
                   filt=lambda value: '')

    assert lines[0] == '昵称：未知  Lv?'
    assert not any(line.startswith('签名：') for line in lines)


def test_newlines_in_nickname_or_signature_cannot_forge_a_section():
    data = {'user_info': {'user_name': '布丁\n【冒险】', 'user_comment': 'a\r\nb'}}

    lines = _lines(data)

    assert lines[0] == '昵称：布丁 【冒险】  Lv?'
    assert '签名：a b' in lines
    assert lines.count('【冒险】') == 1
