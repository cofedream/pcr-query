# -*- coding: utf-8 -*-
'''profile.mode 的行为测试：detail_query_mode 的缺省与回退。

全部用 tmp_path，不碰真实 config.json；不 import 插件入口。
'''
import json

import pytest

from profile.mode import DEFAULT_MODE, load_detail_mode


def _write(tmp_path, value):
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(value), encoding='utf-8')
    return path


def test_missing_file_is_text_without_warning(tmp_path):
    warnings = []

    mode = load_detail_mode(tmp_path / 'nope.json', warn=warnings.append)

    assert mode == DEFAULT_MODE == 'text'
    assert warnings == []


def test_missing_field_is_text(tmp_path):
    path = _write(tmp_path, {'game': {}})

    assert load_detail_mode(path) == 'text'


def test_image_mode_is_loaded(tmp_path):
    path = _write(tmp_path, {'detail_query_mode': 'image'})

    assert load_detail_mode(path) == 'image'


@pytest.mark.parametrize('value', ['IMAGE', ' Image ', 'image'])
def test_mode_is_case_and_space_insensitive(tmp_path, value):
    path = _write(tmp_path, {'detail_query_mode': value})

    assert load_detail_mode(path) == 'image'


@pytest.mark.parametrize('value', ['video', '', 1, None, ['image']])
def test_invalid_mode_falls_back_with_warning(tmp_path, value):
    path = _write(tmp_path, {'detail_query_mode': value})
    warnings = []

    assert load_detail_mode(path, warn=warnings.append) == 'text'
    if value is not None:
        assert warnings


def test_bad_json_falls_back_with_warning(tmp_path):
    path = tmp_path / 'config.json'
    path.write_text('{', encoding='utf-8')
    warnings = []

    assert load_detail_mode(path, warn=warnings.append) == 'text'
    assert warnings


def test_top_level_not_object_falls_back_with_warning(tmp_path):
    path = _write(tmp_path, ['image'])
    warnings = []

    assert load_detail_mode(path, warn=warnings.append) == 'text'
    assert warnings
