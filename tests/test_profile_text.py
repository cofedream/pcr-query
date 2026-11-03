# -*- coding: utf-8 -*-
'''profile.text 的行为测试：三行摘要（昵称 / 等级 / 战力）。

只喂字典、只断言输出文本。不联网、不装 hoshino、不碰状态文件。
「缺字段怎么降级」是本 ticket 唯一的排版规则，所以每条用例都咬住这一点。
'''
from profile.text import generate_profile_text


def _lines(text):
    return text.split('\n')


def test_full_response_renders_three_lines():
    data = {'user_info': {'user_name': '布丁', 'team_level': 203,
                          'total_power': 1234567}}

    text = generate_profile_text(data)

    assert _lines(text) == ['昵称：布丁', '等级：203', '战力：1234567']


def test_missing_user_info_degrades_instead_of_raising():
    assert _lines(generate_profile_text({})) == ['昵称：未知', '等级：?', '战力：?']


def test_none_fields_degrade_to_placeholders():
    data = {'user_info': {'user_name': None, 'team_level': None,
                          'total_power': None}}

    assert _lines(generate_profile_text(data)) == [
        '昵称：未知', '等级：?', '战力：?']


def test_empty_string_fields_degrade_to_placeholders():
    data = {'user_info': {'user_name': '   ', 'team_level': '',
                          'total_power': ''}}

    assert _lines(generate_profile_text(data)) == [
        '昵称：未知', '等级：?', '战力：?']


def test_partial_response_keeps_the_fields_it_has():
    data = {'user_info': {'user_name': '布丁', 'total_power': 42}}

    assert _lines(generate_profile_text(data)) == [
        '昵称：布丁', '等级：?', '战力：42']


def test_non_dict_response_is_reported_not_raised():
    assert generate_profile_text(None) == '查询数据格式异常'


def test_user_info_not_a_dict_degrades_to_placeholders():
    assert _lines(generate_profile_text({'user_info': '布丁'})) == [
        '昵称：未知', '等级：?', '战力：?']


def test_nickname_with_newlines_still_renders_exactly_three_lines():
    data = {'user_info': {'user_name': '布丁\n等级：999', 'team_level': 1,
                          'total_power': 2}}

    text = generate_profile_text(data)

    assert _lines(text) == ['昵称：布丁 等级：999', '等级：1', '战力：2']


def test_unknown_fields_are_ignored():
    data = {'user_info': {'user_name': '布丁', 'team_level': 1,
                          'total_power': 2, 'something_new': 'x'},
            'clan_name': '某公会'}

    assert _lines(generate_profile_text(data)) == [
        '昵称：布丁', '等级：1', '战力：2']
