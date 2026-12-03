# -*- coding: utf-8 -*-
'''profile.card 的行为测试：三张图的尺寸、降级、头像加载与两处旧 bug 的修正。

不联网：头像用内存里的纯色图，`load_avatar` 是 stub；name_of / filt 也显式传桩。
Pillow 没装时整个模块跳过（其余测试照跑）。
'''
import asyncio
import json
from pathlib import Path

import pytest

pytest.importorskip('PIL.Image')
from PIL import Image  # noqa: E402

from profile.card import (  # noqa: E402
    _comment_lines,
    generate_profile_images,
    needed_chara_ids,
    quest_line,
    render_info_card,
    render_support_card,
    render_talent_card,
    viewer_id_groups,
)
from profile.paths import ASSETS_DIR, FONT_PATH  # noqa: E402

FIXTURE = Path(__file__).parent / 'fixtures' / 'profile.json'


def _sample():
    return json.loads(FIXTURE.read_text(encoding='utf-8'))


def _identity(value):
    return value


def _name_of(raw):
    return f'角色{raw}'


def _avatars():
    return {chara_id: Image.new('RGBA', (128, 128),
                                (chara_id % 255, 90, 160, 255))
            for chara_id in needed_chara_ids(_sample())}


def _render(renderer, data=None, **kwargs):
    kwargs.setdefault('avatars', _avatars())
    kwargs.setdefault('name_of', _name_of)
    kwargs.setdefault('filt', _identity)
    return renderer(_sample() if data is None else data, **kwargs)


# ---------------------------------------------------------------------------
# 尺寸与素材
# ---------------------------------------------------------------------------

def test_assets_and_font_are_bundled():
    assert (Path(ASSETS_DIR) / 'template.png').is_file()
    assert (Path(ASSETS_DIR) / 'support.png').is_file()
    assert (Path(ASSETS_DIR) / 'background.png').is_file()
    assert (Path(ASSETS_DIR) / 'yuansu.png').is_file()
    assert (Path(ASSETS_DIR) / 'frame' / 'color.png').is_file()
    assert Path(FONT_PATH).is_file()


def test_info_card_size_and_mode():
    image = _render(render_info_card)

    assert image.size == (603, 1097)
    assert image.mode == 'RGBA'


def test_support_card_size_and_mode():
    image = _render(render_support_card)

    assert image.size == (1902, 830)
    assert image.mode == 'RGBA'


def test_talent_card_size_and_mode():
    image = render_talent_card(_sample())

    assert image.size == (1920, 1080)
    assert image.mode == 'RGBA'


def test_talent_card_is_skipped_without_talent_data():
    for data in ({}, {'quest_info': {'talent_quest': []}},
                 {'quest_info': {'talent_quest': 'x'}},
                 {'user_info': {'princess_knight_rank_total_exp': 5}}):
        assert render_talent_card(data) is None


def test_talent_card_skips_unknown_entries():
    image = render_talent_card({'quest_info': {'talent_quest': [
        'not-a-dict',
        {'talent_id': 99, 'clear_count': 3},
        {'talent_id': None, 'clear_count': 3},
    ]}})

    assert image.size == (1920, 1080)


# ---------------------------------------------------------------------------
# 降级：空数据 / 缺字段 / 缺头像 / 非法支援位
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('data', [
    {},
    {'user_info': 'not-a-dict'},
    {'user_info': {}},
    {'quest_info': 'not-a-dict'},
    {'favorite_unit': None, 'friend_support_units': None,
     'clan_support_units': None},
])
def test_info_and_support_cards_survive_bad_data(data):
    assert render_info_card(data, avatars={}, filt=_identity,
                            name_of=_name_of).size == (603, 1097)
    assert render_support_card(data, avatars={}, filt=_identity,
                               name_of=_name_of).size == (1902, 830)


def test_missing_avatars_use_placeholders():
    image = render_info_card(_sample(), avatars={}, name_of=_name_of,
                             filt=_identity)

    assert image.size == (603, 1097)


@pytest.mark.parametrize('items', [
    [None, 'not-a-dict'],
    [{'position': None}, {'position': 'x'}, {'position': 9}],
    [{'position': 1}, {'position': 2, 'unit_data': 'not-a-dict'}],
])
def test_invalid_support_entries_do_not_raise(items):
    data = {'friend_support_units': items, 'clan_support_units': items}

    image = render_support_card(data, avatars={}, name_of=_name_of,
                                filt=_identity)

    assert image.size == (1902, 830)



# ---------------------------------------------------------------------------
# 旧实现的两处修正
# ---------------------------------------------------------------------------

def test_viewer_id_keeps_all_13_digits():
    assert viewer_id_groups(1234567890123) == '1  234  567  890  123'
    assert viewer_id_groups('1234567890123').endswith('890  123')
    assert viewer_id_groups(1234) == '1  234'


def test_quest_line_contains_both_hard_and_very_hard():
    quest_info = {'hard_quest': [46, 3, '46-3'],
                  'very_hard_quest': [38, 2, '38-2']}

    assert quest_line(quest_info, _identity) == 'H46-3 / VH38-2'


def test_comment_is_wrapped_every_25_chars():
    assert _comment_lines('a' * 30) == ['a' * 25, 'a' * 5]
    assert _comment_lines('') == []


# ---------------------------------------------------------------------------
# 角色 id 收集与 async 编排
# ---------------------------------------------------------------------------

def test_needed_chara_ids_are_deduplicated_and_sorted():
    data = _sample()
    data['friend_support_units'].append(
        {'position': 3, 'unit_data': {'id': 100231}})

    assert needed_chara_ids(data) == [1001, 1002, 1003, 1004, 1005, 1006, 1007]
    assert needed_chara_ids({'favorite_unit': {'id': 100131}}) == [1001]
    assert needed_chara_ids({}) == []
    assert needed_chara_ids('not-a-dict') == []


def test_generate_profile_images_loads_each_chara_once():
    calls = []

    async def loader(chara_id):
        calls.append(chara_id)
        return Image.new('RGBA', (128, 128), (10, 20, 30, 255))

    images = asyncio.run(generate_profile_images(
        _sample(), load_avatar=loader, name_of=_name_of, filt=_identity))

    assert calls == [1001, 1002, 1003, 1004, 1005, 1006, 1007]
    assert [image.size for image in images] == [
        (603, 1097), (1902, 830), (1920, 1080)]


def test_avatar_loader_exception_falls_back_to_placeholder():
    async def boom(chara_id):
        raise RuntimeError(f'no icon for {chara_id}')

    images = asyncio.run(generate_profile_images(
        _sample(), load_avatar=boom, name_of=_name_of, filt=_identity))

    assert len(images) == 3
    assert images[0].size == (603, 1097)


def test_generate_profile_images_without_any_unit_ids():
    async def loader(chara_id):  # pragma: no cover - 不应被调用
        raise AssertionError('loader should not run')

    images = asyncio.run(generate_profile_images(
        {}, load_avatar=loader, name_of=_name_of, filt=_identity))

    assert [image.size for image in images] == [(603, 1097), (1902, 830)]
