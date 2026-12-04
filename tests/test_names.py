# -*- coding: utf-8 -*-
'''profile.names 的行为测试：随包国服官译表。

不联网、不装 hoshino：直接查随包的 `profile/chara_names.csv`。
'''
from pathlib import Path

from profile.names import CSV_PATH, chara_name


def test_csv_is_bundled():
    assert Path(CSV_PATH).is_file()
    assert Path(CSV_PATH).stat().st_size > 0


def test_chara_name_returns_cn_official_name():
    '''国服官译，不是台服官译（`日和` 是台服，国服是 `日和莉`）。'''
    assert chara_name(1001) == '日和莉'
    assert chara_name(1004) == '未奏希'
    assert chara_name(1014) == '香澄'
    assert chara_name(1038) == '栞'
    assert chara_name(1076) == '可可萝（夏日）'


def test_unknown_chara_returns_none():
    assert chara_name(1901) is None
    assert chara_name(999999) is None


def test_bad_input_returns_none_instead_of_raising():
    assert chara_name(None) is None
    assert chara_name('not-a-number') is None


def test_lookup_accepts_str_id():
    '''响应里的 id 可能先是字符串，调用方不一定先转 int。'''
    assert chara_name('1001') == '日和莉'
