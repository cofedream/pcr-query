# -*- coding: utf-8 -*-
'''详细查询 · 图片版：资料卡 / 支援图 / 深域图。

坐标、字号、粘贴顺序照搬旧实现（pcrjjc2 的 create_img.py），素材与字体随包放在
`profile/assets/`、`profile/fonts/`，不再依赖旧插件目录。

三个同步渲染函数接收 ``avatars``（角色 id -> PIL 图片），因此测试不需要联网；
``generate_profile_images`` 负责 async 编排：收集角色 id、并发加载头像、把绘制
丢进线程，返回 ``[资料卡, 支援图]`` 或 ``[资料卡, 支援图, 深域图]``。

头像框固定用 `profile/assets/frame/color.png`，不再有按 QQ 更换的指令。

与旧实现的三处有意差异：
- viewer_id 画全 13 位分组（旧实现只画前三组，末尾 4 位被吞）；
- 推图第二行画成一整段 ``H… / VH…``（旧实现把 very-hard 叠在 ``VH`` 上）；
- 缺字段 / 缺头像降级成占位，不再让整张卡生成失败。

本模块 import PIL；入口要延迟 import 它，没装 Pillow 时不能让「查公会」也挂掉。
'''
import asyncio
import logging
import os
import time
from functools import lru_cache

from PIL import Image, ImageColor, ImageDraw, ImageFont

from .paths import ASSETS_DIR, FONT_PATH, FRAME_PATH, TALENT_DIR
from .rank import query_knight_exp_rank
from .text import (default_filt, default_name_filt, default_name_of,
                   quest_text, server_name, spaced, support_map,
                   talent_quest_progress, text_line, unit_id, unit_name)

logger = logging.getLogger(__name__)

# 深域 talent_id -> 图标文件名
TALENT_ICON_FILES = {
    1: 'fire.png',
    2: 'water.png',
    3: 'wind.png',
    4: 'light.png',
    5: 'darkness.png',
}

# 支援位：(所属列表, position, 在 support.png 上的 bbox)
SUPPORT_SLOTS = (
    ('friend', 1, (1284, 156)),
    ('friend', 2, (1284, 459)),
    ('clan', 1, (43, 156)),
    ('clan', 2, (43, 459)),
    ('clan', 3, (665, 156)),
    ('clan', 4, (665, 459)),
)

_BLACK = (77, 76, 81, 255)
_WHITE = (255, 255, 255, 255)
_PLACEHOLDER = (168, 168, 168, 255)


@lru_cache(maxsize=None)
def _font(size):
    '''按字号缓存字体：OTF 有 8 MB，别每次画字都重新加载。'''
    return ImageFont.truetype(FONT_PATH, int(size))


def _measure(font, text) -> tuple:
    '''兼容 Pillow 10+：getlength 取代已移除的 getsize，高度用字号代替。'''
    return round(font.getlength(text)), font.size


def _open_asset(name) -> Image.Image:
    with Image.open(os.path.join(ASSETS_DIR, name)) as img:
        return img.convert('RGBA')


def _value(raw, key, default='?'):
    '''取一个展示用字段；缺失 / None / 空串回退 default。'''
    value = raw.get(key)
    return default if value is None or value == '' else value


def _as_int(value, default=0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _chara_id(raw):
    '''网络角色 id（形如 100131）-> 角色 id；不是数字时返回 None。'''
    try:
        return unit_id(raw)
    except (TypeError, ValueError):
        return None


def _ts(value, fmt) -> str:
    try:
        return time.strftime(fmt, time.localtime(int(value)))
    except (TypeError, ValueError, OSError, OverflowError):
        return '未知'


def _comment_lines(comment, step=25) -> list:
    '''签名按固定长度切行（旧实现按 25 字切，超出画面就溢出）。'''
    return [comment[i:i + step] for i in range(0, len(comment), step)]


def viewer_id_groups(viewer_id) -> str:
    '''viewer_id 从个位向前每三位一组，与文字版一致。'''
    return spaced(3, str(viewer_id))


def quest_line(quest_info, filt) -> str:
    '''推图第二行：H 与 VH 画成一段，右对齐到同一条基线。'''
    hard = quest_text(quest_info.get('hard_quest'), filt)
    very_hard = quest_text(quest_info.get('very_hard_quest'), filt)
    return f'H{hard} / VH{very_hard}'


def _placeholder(size: int) -> Image.Image:
    '''头像缺失时的灰底白问号，保证整张卡仍能生成。'''
    image = Image.new('RGBA', (size, size), _PLACEHOLDER)
    try:
        draw = ImageDraw.Draw(image)
        draw.text((size / 2, size / 2), '?', fill=_WHITE, anchor='mm',
                  font=_font(max(8, int(size * 0.6))))
    except Exception as e:  # 字体缺失也不该让占位图失败
        logger.warning(f'绘制头像占位符失败：{type(e).__name__} {e}')
    return image


def _avatar(avatars, raw, size: int) -> Image.Image:
    '''取一个头像并缩放到 size；取不到就是占位图。'''
    chara_id = _chara_id(raw)
    image = avatars.get(chara_id) if chara_id is not None else None
    if isinstance(image, Image.Image):
        try:
            return image.convert('RGBA').resize((size, size))
        except Exception as e:
            logger.warning(f'缩放角色 {chara_id} 头像失败：{type(e).__name__} {e}')
    return _placeholder(size)


def _frame_image() -> Image.Image:
    '''固定头像框 `color.png`；素材被删就返回 None，资料卡照常出。'''
    try:
        with Image.open(FRAME_PATH) as img:
            return img.convert('RGBA')
    except Exception as e:
        logger.warning(f'读取头像框 {FRAME_PATH} 失败：{type(e).__name__} {e}')
        return None


def _paste_avatar(im, avatars, raw, size, box) -> None:
    avatar = _avatar(avatars, raw, size)
    im.paste(avatar, box, mask=avatar)


def _paste_frame(im, frame_img, size, box) -> None:
    if frame_img is None:
        return
    try:
        frame = frame_img.resize((size, size))
        im.paste(frame, box, mask=frame)
    except Exception as e:
        logger.warning(f'粘贴头像框失败：{type(e).__name__} {e}')


# ---------------------------------------------------------------------------
# 需要的角色 id
# ---------------------------------------------------------------------------

def _support_items(data):
    '''一份数据里的全部支援位条目（两个列表都算）。'''
    for list_name in ('friend_support_units', 'clan_support_units'):
        items = data.get(list_name)
        if not isinstance(items, (list, tuple)):
            continue
        for item in items:
            if isinstance(item, dict):
                yield item


def needed_chara_ids(data) -> list:
    '''三张图要加载的、去重后的角色 id，顺序稳定，方便测试。'''
    if not isinstance(data, dict):
        return []
    ids = set()

    favorite = data.get('favorite_unit')
    if isinstance(favorite, dict) and favorite.get('id'):
        chara_id = _chara_id(favorite.get('id'))
        if chara_id is not None:
            ids.add(chara_id)

    for item in _support_items(data):
        unit = item.get('unit_data')
        if isinstance(unit, dict) and unit.get('id'):
            chara_id = _chara_id(unit.get('id'))
            if chara_id is not None:
                ids.add(chara_id)

    return sorted(ids)


# ---------------------------------------------------------------------------
# 资料卡
# ---------------------------------------------------------------------------

def render_info_card(data, avatars=None,
                     name_of=None, filt=None) -> Image.Image:
    '''个人资料卡（603×1097）。'''
    data = data if isinstance(data, dict) else {}
    user_info = data.get('user_info')
    user_info = user_info if isinstance(user_info, dict) else {}
    quest_info = data.get('quest_info')
    quest_info = quest_info if isinstance(quest_info, dict) else {}
    avatars = avatars or {}
    name_of = name_of or default_name_of
    filt = filt or default_filt

    im = _open_asset('template.png')
    favorite = data.get('favorite_unit')
    favorite = favorite if isinstance(favorite, dict) else {}
    _paste_avatar(im, avatars, favorite.get('id'), 90, (44, 150))
    _paste_frame(im, _frame_image(), 100, (39, 145))

    font = _font(18)
    small = _font(16)
    draw = ImageDraw.Draw(im)

    def right(x_right, y, text, fnt=small, fill=_BLACK):
        width = _measure(fnt, text)[0]
        draw.text((x_right - width, y), text, font=fnt, fill=fill)

    # 个人信息
    draw.text((194, 120), text_line(user_info.get('user_name'), filt) or '未知',
              font=font, fill=_BLACK)
    right(568, 168, str(_value(user_info, 'team_level')))
    right(568, 210, str(_value(user_info, 'total_power')))
    right(568, 250, text_line(data.get('clan_name') or '无', filt) or '无')

    comment = text_line(user_info.get('user_comment'), filt)
    for index, line in enumerate(_comment_lines(comment)):
        draw.text((170, 310 + index * 22), line, font=small, fill=_BLACK)

    login_date = _ts(user_info.get('last_login_time'), '%Y/%m/%d')
    login_time = _ts(user_info.get('last_login_time'), '%H:%M:%S')
    draw.text((34, 350), f'{login_date}\n{login_time}',
              font=small, fill=_BLACK)
    draw.text((34, 392), server_name, font=small, fill=_BLACK)

    # 冒险经历
    right(550, 498, quest_text(quest_info.get('normal_quest'), filt))
    right(550, 530, quest_line(quest_info, filt))

    # 竞技场
    right(550, 598, _ts(user_info.get('arena_time'), '%Y/%m/%d'))
    right(550, 630, f'{_value(user_info, "arena_group")}场')
    right(550, 662, f'{_value(user_info, "arena_rank")}名')
    right(550, 704, _ts(user_info.get('grand_arena_time'), '%Y/%m/%d'))
    right(550, 738, f'{_value(user_info, "grand_arena_group")}场')
    right(550, 772, f'{_value(user_info, "grand_arena_rank")}名')

    # 解锁数 / 露娜塔
    right(550, 844, str(_value(user_info, 'unit_num')))
    right(550, 880, str(_value(user_info, 'open_story_num')))
    right(550, 949, f'{_value(user_info, "tower_cleared_floor_num")}阶')
    right(550, 984, str(_value(user_info, 'tower_cleared_ex_quest_count')))

    # viewer_id：居中在底部白条上
    viewer_id = user_info.get('viewer_id')
    if viewer_id:
        text = viewer_id_groups(viewer_id)
        width = _measure(font, text)[0]
        draw.text((138 + (460 - 138) / 2 - width / 2, 1058), text,
                  font=font, fill=_WHITE)

    return im


# ---------------------------------------------------------------------------
# 支援图
# ---------------------------------------------------------------------------

def _render_support_slot(im, item, bbox, frame_img, avatars,
                         name_of, name_filt) -> None:
    unit = item.get('unit_data')
    unit = unit if isinstance(unit, dict) else {}

    slot = _open_asset('yuansu.png')
    _paste_avatar(slot, avatars, unit.get('id'), 115, (28, 78))
    _paste_frame(slot, frame_img, 128, (22, 72))

    draw = ImageDraw.Draw(slot)
    rgb = ImageColor.getrgb('#4e4e4e')
    font = _font(30)
    draw.text((167, 36.86), unit_name(unit.get('id'), name_of, name_filt),
              font=font, fill=rgb)
    draw.text((340, 101.8), str(_value(unit, 'unit_level')),
              font=font, fill=rgb)
    draw.text((340, 159.09), str(_value(unit, 'promotion_level')),
              font=font, fill=rgb)
    im.paste(slot, bbox)


def render_support_card(data, avatars=None,
                        name_of=None, name_filt=None) -> Image.Image:
    '''支援界面（1902×830）：好友 1–2、地下城 1–2、战队 1–2。

    图上只有角色名和等级 / 品级，没有自由文本，所以没有 ``filt`` 参数 ——
    角色名只过 ``name_filt``。别在这里加回 ``filt``：名字不是用户输入，
    过敏感词只会把 `日和` 打成 `*和`。
    '''
    data = data if isinstance(data, dict) else {}
    avatars = avatars or {}
    name_of = name_of or default_name_of
    name_filt = name_filt or default_name_filt

    im = _open_asset('support.png')
    frame_img = _frame_image()
    support = support_map(data)
    for key, position, bbox in SUPPORT_SLOTS:
        item = support.get((key, position))
        if not item:
            continue  # 未设置：模板上留空
        _render_support_slot(im, item, bbox, frame_img, avatars,
                             name_of, name_filt)
    return im


# ---------------------------------------------------------------------------
# 深域图
# ---------------------------------------------------------------------------

def render_talent_card(data):
    '''深域 + 公主骑士进度图（1920×1080）；没有深域数据时返回 None。'''
    data = data if isinstance(data, dict) else {}
    quest_info = data.get('quest_info')
    quest_info = quest_info if isinstance(quest_info, dict) else {}
    talent_quest = quest_info.get('talent_quest')
    if not isinstance(talent_quest, (list, tuple)) or not talent_quest:
        return None

    user_info = data.get('user_info')
    user_info = user_info if isinstance(user_info, dict) else {}
    knight_exp = _as_int(user_info.get('princess_knight_rank_total_exp'))

    im = _open_asset('background.png')
    draw = ImageDraw.Draw(im)
    fnt = _font(40)
    dark = ImageColor.getrgb('#4e4e4e')

    for talent in talent_quest:
        if not isinstance(talent, dict):
            continue
        try:
            talent_id = int(talent.get('talent_id'))
        except (TypeError, ValueError):
            continue
        icon_file = TALENT_ICON_FILES.get(talent_id)
        if icon_file is None:
            continue
        bbox = (200 + (talent_id - 1) * 320, 290)

        try:
            with Image.open(os.path.join(TALENT_DIR, icon_file)) as icon:
                icon = icon.convert('RGBA').resize((240, 320), Image.LANCZOS)
            im.paste(icon, bbox, mask=icon)
        except Exception as e:
            logger.warning(f'深域图标 {icon_file} 绘制失败：{type(e).__name__} {e}')

        quest = talent_quest_progress(talent.get('clear_count'))
        width = _measure(fnt, quest)[0]
        draw.text((bbox[0] + 120 - width / 2, 650), quest, font=fnt, fill=dark)

    # 公主骑士经验 / RANK
    try:
        with Image.open(os.path.join(TALENT_DIR, 'knight_rank.png')) as banner:
            banner = banner.convert('RGBA').resize((517, 61))
    except Exception as e:
        logger.warning(f'公主骑士横幅绘制失败：{type(e).__name__} {e}')
        banner = None

    rows = (
        ((701, 729), 740, '公主骑士经验', str(knight_exp)),
        ((701, 849), 860, '公主骑士RANK',
         str(query_knight_exp_rank(knight_exp))),
    )
    for bbox, text_y, label, value in rows:
        if banner is not None:
            im.paste(banner, bbox, mask=banner)
        draw.text((735, text_y), label, font=fnt, fill=_WHITE)
        width = _measure(fnt, value)[0]
        draw.text((1205 - width, text_y - 2), value, font=fnt, fill=dark)

    return im


# ---------------------------------------------------------------------------
# 编排
# ---------------------------------------------------------------------------

def _render_all(data, avatars, name_of, filt, name_filt) -> list:
    images = [
        render_info_card(data, avatars, name_of, filt),
        render_support_card(data, avatars, name_of, name_filt),
    ]
    talent = render_talent_card(data)
    if talent is not None:
        images.append(talent)
    return images


async def default_load_avatar(chara_id):
    '''默认头像来源：星乃本体的 priconne 缓存（与旧实现同一套）。

    `...` 是本插件包的上一层（hoshino.modules），因此本模块必须待在插件包
    下一层。测试注入 load_avatar 时不会走到这里，也就不需要 hoshino。
    '''
    try:
        from ...priconne import chara
        obj = chara.fromid(int(chara_id))
        icon = await obj.get_icon()
    except Exception as e:
        logger.warning(f'获取角色 {chara_id} 头像失败：{type(e).__name__} {e}')
        return None

    path = getattr(icon, 'path', None)
    if not path:
        return None
    try:
        with Image.open(path) as img:
            return img.convert('RGBA').copy()
    except Exception as e:
        logger.warning(f'读取角色 {chara_id} 头像失败：{path}: '
                       f'{type(e).__name__} {e}')
        return None


async def generate_profile_images(data, load_avatar=None,
                                  name_of=None, filt=None,
                                  name_filt=None) -> list:
    '''取齐头像后生成 2–3 张图；头像失败只降级成占位，不抛异常。'''
    load_avatar = load_avatar or default_load_avatar
    chara_ids = needed_chara_ids(data)

    avatars = {}
    if chara_ids:
        results = await asyncio.gather(
            *(load_avatar(chara_id) for chara_id in chara_ids),
            return_exceptions=True,
        )
        for chara_id, result in zip(chara_ids, results):
            if isinstance(result, BaseException):
                logger.warning(f'加载角色 {chara_id} 头像异常：'
                               f'{type(result).__name__} {result}')
                avatars[chara_id] = None
            else:
                avatars[chara_id] = result

    return await asyncio.to_thread(
        _render_all, data, avatars,
        name_of or default_name_of, filt or default_filt,
        name_filt or default_name_filt)
