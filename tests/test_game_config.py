# -*- coding: utf-8 -*-
'''game.config 的行为测试：读一份临时 config.json 的 game 段。

只断言外部行为：拿到的字段、是否算「已配置」、warning 的条数与内容。
所有用例都在 tmp_path 里摆现场，绝不读仓库里真实的 config.json，
也不 import 会拉 hoshino 的插件入口。
'''
import json
import os

from game import config as config_module
from game.config import load_game_config


def _write(tmp_path, payload):
    path = tmp_path / 'config.json'
    if isinstance(payload, str):
        path.write_text(payload, encoding='utf-8')
    else:
        path.write_text(json.dumps(payload), encoding='utf-8')
    return str(path)


def _load(path):
    warnings = []
    cfg = load_game_config(path, warn=warnings.append)
    return cfg, warnings


def test_account_and_password_alone_are_enough(tmp_path):
    path = _write(tmp_path, {'game': {'account': '13800000000',
                                      'password': 'p@ss'}})

    cfg, warnings = _load(path)

    assert cfg == {'account': '13800000000', 'password': 'p@ss',
                   'platform': 2, 'channel': 1, 'configured': True}
    assert warnings == []


def test_platform_and_channel_can_be_overridden(tmp_path):
    path = _write(tmp_path, {'game': {'account': 'a', 'password': 'b',
                                      'platform': 3, 'channel': 2}})

    cfg, warnings = _load(path)

    assert (cfg['platform'], cfg['channel']) == (3, 2)
    assert warnings == []


def test_default_path_is_the_plugin_config_json(tmp_path):
    plugin_dir = os.path.dirname(os.path.dirname(
        os.path.abspath(config_module.__file__)))

    assert config_module.DEFAULT_CONFIG_PATH == os.path.join(
        plugin_dir, 'config.json')


def test_missing_file_is_unconfigured_with_one_warning(tmp_path):
    cfg, warnings = _load(str(tmp_path / 'config.json'))

    assert cfg['configured'] is False
    assert (cfg['account'], cfg['password']) == ('', '')
    assert len(warnings) == 1
    assert 'config.json' in warnings[0]


def test_broken_json_is_unconfigured_with_one_warning(tmp_path):
    path = _write(tmp_path, '{"game": {"account": ')

    cfg, warnings = _load(path)

    assert cfg['configured'] is False
    assert len(warnings) == 1
    assert 'JSON' in warnings[0] or '读取' in warnings[0]


def test_top_level_not_an_object_is_unconfigured_with_one_warning(tmp_path):
    path = _write(tmp_path, '[1, 2, 3]')

    cfg, warnings = _load(path)

    assert cfg['configured'] is False
    assert len(warnings) == 1


def test_game_section_missing_is_unconfigured_with_one_warning(tmp_path):
    path = _write(tmp_path, {'clan_index': {'sessdata': ''}})

    cfg, warnings = _load(path)

    assert cfg['configured'] is False
    assert len(warnings) == 1
    assert 'game' in warnings[0]


def test_game_section_not_an_object_is_unconfigured(tmp_path):
    path = _write(tmp_path, {'game': 'account,password'})

    cfg, warnings = _load(path)

    assert cfg['configured'] is False
    assert len(warnings) == 1


def test_empty_credentials_are_unconfigured_without_warning(tmp_path):
    path = _write(tmp_path, {'game': {'account': '', 'password': '',
                                      'platform': 2, 'channel': 1}})

    cfg, warnings = _load(path)

    assert cfg['configured'] is False
    assert warnings == []


def test_half_filled_credentials_are_unconfigured_without_warning(tmp_path):
    path = _write(tmp_path, {'game': {'account': '13800000000'}})

    cfg, warnings = _load(path)

    assert cfg['configured'] is False
    assert cfg['password'] == ''
    assert warnings == []


def test_non_string_credentials_fall_back_with_one_warning(tmp_path):
    path = _write(tmp_path, {'game': {'account': 13800000000,
                                      'password': 123456}})

    cfg, warnings = _load(path)

    assert cfg['configured'] is False
    assert (cfg['account'], cfg['password']) == ('', '')
    assert len(warnings) == 1


def test_non_integer_platform_falls_back_with_one_warning(tmp_path):
    path = _write(tmp_path, {'game': {'account': 'a', 'password': 'b',
                                      'platform': 'android',
                                      'channel': True}})

    cfg, warnings = _load(path)

    assert (cfg['platform'], cfg['channel']) == (2, 1)
    assert cfg['configured'] is True
    assert len(warnings) == 1
    assert '未配置' not in warnings[0]


def test_account_whitespace_is_trimmed_but_password_is_not(tmp_path):
    path = _write(tmp_path, {'game': {'account': '  a  ', 'password': ' b '}})

    cfg, _ = _load(path)

    assert (cfg['account'], cfg['password']) == ('a', ' b ')


def test_unknown_keys_are_ignored(tmp_path):
    path = _write(tmp_path, {'game': {'account': 'a', 'password': 'b',
                                      '_comment': '填了就能查',
                                      'admin': 123456}})

    cfg, warnings = _load(path)

    assert cfg['configured'] is True
    assert warnings == []


def test_reader_works_without_a_warn_callback(tmp_path):
    cfg = load_game_config(str(tmp_path / 'config.json'))

    assert cfg['configured'] is False
