# -*- coding: utf-8 -*-
'''game.state 的行为测试：状态目录在哪、设备指纹与游戏版本怎么落盘。

用 tmp_path 当状态目录，断言三件事：目录会被建出来、版本文件缺失时用内置
默认版本 11.7.2、已有文件时只读不重写（设备指纹不能被换掉）。
'''
import json
import os

from game import state


def _prepare(tmp_path):
    return state.prepare(str(tmp_path / 'pcr_query'))


def test_paths_stay_under_the_pcr_query_directory(tmp_path):
    info = state.paths(str(tmp_path / 'pcr_query'))

    assert info['dir'] == os.path.join(str(tmp_path), 'pcr_query')
    assert info['device'] == os.path.join(info['dir'], 'device.json')
    assert info['version'] == os.path.join(info['dir'], 'version.txt')


def test_default_state_dir_is_under_hoshino(tmp_path):
    assert state.DEFAULT_STATE_DIR == os.path.expanduser(
        '~/.hoshino/pcr_query')


def test_prepare_creates_directory_and_defaults_the_version(tmp_path):
    info = _prepare(tmp_path)

    assert os.path.isdir(info['dir'])
    assert info['game_version'] == '11.7.2'
    assert os.path.isfile(info['device'])
    assert not os.path.exists(info['version'])  # 只读：没版本文件就不造一个


def test_device_fingerprint_is_reused_not_regenerated(tmp_path):
    first = _prepare(tmp_path)
    generated = json.loads(open(first['device'], encoding='utf-8').read())

    second = _prepare(tmp_path)
    again = json.loads(open(second['device'], encoding='utf-8').read())

    assert first['identity']['DEVICE-ID'] == second['identity']['DEVICE-ID']
    assert generated == again


def test_version_file_wins_over_the_bundled_default(tmp_path):
    info = state.paths(str(tmp_path / 'pcr_query'))
    os.makedirs(info['dir'])
    with open(info['version'], 'w', encoding='utf-8') as fp:
        fp.write('12.0.1\n')

    prepared = state.prepare(info['dir'])

    assert prepared['game_version'] == '12.0.1'


def test_blank_version_file_falls_back_to_the_bundled_default(tmp_path):
    info = state.paths(str(tmp_path / 'pcr_query'))
    os.makedirs(info['dir'])
    open(info['version'], 'w', encoding='utf-8').close()

    assert state.prepare(info['dir'])['game_version'] == '11.7.2'


def test_write_version_round_trips(tmp_path):
    info = state.paths(str(tmp_path / 'pcr_query'))
    os.makedirs(info['dir'])

    state.write_version(info['version'], '12.3.4')

    assert state.read_version(info['version']) == '12.3.4'
