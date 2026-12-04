# -*- coding: utf-8 -*-
'''详细查询 · 文字版排版：`/profile/get_profile` 的响应 -> 一条能发群里的文本。

段落顺序、文案、间隔空行、常量表（TALENT_NAMES / SUPPORT_SLOTS）、数字分组、
推图进度的形状兼容、区服名，全部照搬旧实现（pcrjjc2 的 create_text.py）：
迁移对群友应当是无感的，同一份响应排出来的字必须一模一样。

三个**可注入**参数，默认实现都延迟导入，所以本模块的 import 只用标准库、
pytest 不装 hoshino / zhconv 也能跑：

    name_of(raw)    响应里的网络角色 id（形如 100131）-> 角色名；
                    默认先查随包的国服官译表（`profile/chara_names.csv`），
                    查不到回落星乃的角色表，两处都没有给「未知角色」
    filt(text)      昵称 / 公会名 / 签名 / 推图进度都要过它；
                    默认是「繁转简 + 敏感词过滤」。只接**用户填的**文本
    name_filt(name) 角色名单独一条过滤；默认原样返回（见下）

角色名**不过敏感词**：名字来自本地角色表，不是任何人的输入。hoshino 的敏感词表里
有单字「日」「插」，过一遍就会把 `日和` 打成 `*和`、`碧(插班生)` 打成 `碧(*班生)`、
「夏日」系列 31 个名字打成 `(夏*)`。旧实现的图片版也是这么分的：`create_img.py`
里只有昵称 / 公会名 / 签名接 `util.filt_message`。

角色名也**不做繁转简**：角色表的第 0 项按约定就是「台服官译简体」，已经是简体，
再转一次只会在 `栞` 上出错 —— zhconv 把它转成 `刊`。

降级规则：字段缺失 / None / 空串 -> 文本类「未知」、数字类「?」、时间「未知」，
绝不抛异常。接口加字段、减字段都不该让查询挂掉。

与旧实现的几处有意差异（都只在旧实现会出丑的输入上体现）：
- 昵称 / 签名里的换行压成空格：否则一条消息能被伪造出整段【冒险】；
- 公主骑士经验不是数字时按 0 处理：旧实现 int() 会把这整次查询炸掉；
- 角色名不再过敏感词（本仓库迁移时多套的一层）、也不再繁转简（旧实现会把
  `栞` 写成 `刊`）。
'''
import re
import time

from .names import chara_name
from .rank import query_knight_exp_rank

server_name = 'bilibili官方服务器'

# 深域 talent_id -> 文本里的简称
TALENT_NAMES = {
    1: '火',
    2: '水',
    3: '风',
    4: '光',
    5: '暗',
}

# 支援位：(所属列表, position) -> 显示名
SUPPORT_SLOTS = (
    ('friend', 1, '好友1'),
    ('friend', 2, '好友2'),
    ('clan', 1, '地下城1'),
    ('clan', 2, '地下城2'),
    ('clan', 3, '战  队1'),
    ('clan', 4, '战  队2'),
)

_NEWLINES = re.compile(r'\r\n|\r|\n')


# ---------------------------------------------------------------------------
# 默认实现：延迟导入，别让 hoshino / zhconv 变成 import 时就要求的东西
# ---------------------------------------------------------------------------

def default_name_of(raw):
    '''默认角色名解析：网络 id 前四位是角色 id，先查随包的国服官译表。

    两层来源：

    1. `profile/chara_names.csv`（`profile.names.chara_name`）—— 从游戏
       `master.db` 的 `unit_data.unit_name` 抽出来的**国服官译**：`日和莉`、
       `未奏希`、`香澄`、`凯露`。由 `tools/gen_chara_names.py` 生成，新角色
       上线后重跑一次即可。
    2. 回落到星乃本体的角色表：`hoshino/modules/priconne/_pcr_data.py` 的
       `CHARA_NAME[id][0]`（星乃每天 5 点从 Ice9Coffee/LandosolRoster 更新）。
       那一项是**台服**官译（`日和`、`禊`、`霞`），只在新角色还没进 CSV 时用。

    两处都查不到给「未知角色」。`...` 是本插件包的上一层（hoshino.modules），
    所以本模块必须待在插件包下一层 —— 挪位置的话这个导入会先失效；测试与
    「没装 hoshino」的部署只用第 1 层，不受影响。
    '''
    try:
        chara_id = unit_id(raw)
    except (TypeError, ValueError):
        return '未知角色'

    name = chara_name(chara_id)
    if name:
        return name

    try:
        from ...priconne import chara
        return chara.fromid(chara_id).name
    except Exception:
        return '未知角色'


def default_filt(value):
    '''默认过滤：繁体转简体 + 敏感词过滤（昵称 / 公会名 / 签名 / 推图进度）。

    只接**用户填的**文本。角色名别走它：敏感词表里有单字「日」/「插」，
    会把官方名打成 `*和`、`碧(*班生)`。
    '''
    import zhconv
    from hoshino import util
    return util.filt_message(zhconv.convert(str(value), 'zh-hans'))


def default_name_filt(value):
    '''角色名的默认过滤：**原样返回**，既不繁转简，也不过敏感词。

    不过敏感词的理由见模块头。不繁转简的理由：角色表的第 0 项本来就是
    「台服官译简体」，已经是简体了，再转一次只会在 `栞` 上出错 —— zhconv 把
    它转成 `刊`，连带 `栞(魔法少女)`、`初音&栞` 一起变成「刊」。
    '''
    return str(value)


# ---------------------------------------------------------------------------
# 取字段：所有「拿不到就降级」的规矩都收在这里
# ---------------------------------------------------------------------------

def text_line(value, filt) -> str:
    '''任意字段 -> 单行字符串；None 当没有，换行压成空格。'''
    if value is None:
        return ''
    return _NEWLINES.sub(' ', filt(str(value))).strip()


def _field(raw, key, default):
    '''取一个数字类字段；缺失 / None / 空串都回退 default。'''
    value = raw.get(key)
    return default if value is None or value == '' else value


def _as_int(value, default=0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _ts(value, fmt: str = '%Y/%m/%d %H:%M:%S') -> str:
    try:
        return time.strftime(fmt, time.localtime(int(value)))
    except (TypeError, ValueError, OSError, OverflowError):
        return '未知'


def unit_id(raw) -> int:
    '''网络数据里的角色 id 形如 100131，取前四位是 chara id'''
    return int(str(raw)[0:4])


def unit_name(raw, name_of, name_filt) -> str:
    '''角色 id -> 名字；解析失败给「未知角色」。

    名字只过 ``name_filt``（默认原样返回），不接敏感词 / 繁转简的 ``filt``。
    '''
    try:
        name = name_of(raw)
    except Exception:
        return '未知角色'
    return (text_line(name, name_filt) if name is not None else '') or '未知角色'


def quest_text(value, filt) -> str:
    '''推图进度：正常形状是 [区, 关, "30-1"]，也兼容短列表与纯字符串'''
    if isinstance(value, (list, tuple)):
        if len(value) >= 3:
            return text_line(value[2], filt) or '未知'
        return (text_line(value[-1], filt) or '未知') if value else '未知'
    return text_line(value, filt) or '未知'


def talent_quest_progress(clear_count) -> str:
    '''深域通关进度：9 区 10 关 -> "9-10"'''
    clear_count = _as_int(clear_count)
    if clear_count <= 0:
        return '未通关'
    area = (clear_count - 1) // 10 + 1
    quest = clear_count % 10 or 10
    return f'{area}-{quest}'


def support_map(data) -> dict:
    '''(列表名, position) -> 支援位条目；非法位置与非字典元素跳过。'''
    indexed = {}
    for key, list_name in (('friend', 'friend_support_units'),
                           ('clan', 'clan_support_units')):
        for item in (data.get(list_name) or []):
            if not isinstance(item, dict):
                continue
            try:
                position = int(item.get('position'))
            except (TypeError, ValueError):
                continue
            indexed.setdefault((key, position), item)
    return indexed


def _support_text(item, name_of, name_filt) -> str:
    if not item:
        return '未设置'
    unit = item.get('unit_data')
    if not isinstance(unit, dict):
        unit = {}
    level = _field(unit, 'unit_level', '?')
    rank = _field(unit, 'promotion_level', '?')
    return (f'{unit_name(unit.get("id"), name_of, name_filt)}  '
            f'Lv{level}  R{rank}')


def spaced(groups_of: int, text: str) -> str:
    '''从个位向前每 groups_of 位一组，避免位数不是整数倍时首组只剩一位'''
    chunks = []
    while len(text) > groups_of:
        chunks.append(text[-groups_of:])
        text = text[:-groups_of]
    if text:
        chunks.append(text)
    return '  '.join(reversed(chunks))


# ---------------------------------------------------------------------------
# 排版
# ---------------------------------------------------------------------------

def generate_profile_text(data, name_of=None, filt=None,
                          name_filt=None) -> str:
    '''/profile/get_profile 的返回值 -> 完整账号详情文本。

    name_of / filt / name_filt 见模块头的说明；不传就用默认实现（延迟导入
    hoshino 那一套）。name_filt 只作用于角色名，默认原样返回。
    非 dict（接口抽风返回列表、字符串、None）时给一句可读的说明而不是异常。
    '''
    if not isinstance(data, dict):
        return '查询数据格式异常'

    name_of = name_of or default_name_of
    filt = filt or default_filt
    name_filt = name_filt or default_name_filt

    user_info = data.get('user_info')
    if not isinstance(user_info, dict):
        user_info = {}
    quest_info = data.get('quest_info')
    if not isinstance(quest_info, dict):
        quest_info = {}

    lines = []
    lines.append(f'昵称：{text_line(user_info.get("user_name"), filt) or "未知"}  '
                 f'Lv{_field(user_info, "team_level", "?")}')
    lines.append(f'战力：{_field(user_info, "total_power", "?")}')
    lines.append(f'公会：{text_line(data.get("clan_name") or "无", filt)}')

    comment = text_line(user_info.get('user_comment') or '', filt)
    if comment:
        lines.append(f'签名：{comment}')

    favorite = data.get('favorite_unit')
    if not isinstance(favorite, dict):
        favorite = {}
    if favorite.get('id'):
        name = unit_name(favorite.get("id"), name_of, name_filt)
        lines.append(f'看板角色：{name}')

    lines.append(f'最后登录：{_ts(user_info.get("last_login_time"))}')
    lines.append(f'区服：{server_name}')

    lines.append('')
    lines.append('【冒险】')
    lines.append(
        '主线：N {normal} / H {hard} / VH {very_hard}'.format(
            normal=quest_text(quest_info.get('normal_quest'), filt),
            hard=quest_text(quest_info.get('hard_quest'), filt),
            very_hard=quest_text(quest_info.get('very_hard_quest'), filt),
        )
    )
    lines.append(
        f'露娜塔：{_field(user_info, "tower_cleared_floor_num", "?")} 阶  '
        f'EX：{_field(user_info, "tower_cleared_ex_quest_count", "?")}'
    )
    lines.append(
        f'角色数：{_field(user_info, "unit_num", "?")}  '
        f'剧情：{_field(user_info, "open_story_num", "?")}'
    )

    lines.append('')
    lines.append('【竞技场】')
    lines.append(
        f'JJC   第{_field(user_info, "arena_group", "?")}场  '
        f'排名{_field(user_info, "arena_rank", "?")}  '
        f'{_ts(user_info.get("arena_time"), "%Y/%m/%d")}'
    )
    lines.append(
        f'PJJC  第{_field(user_info, "grand_arena_group", "?")}场  '
        f'排名{_field(user_info, "grand_arena_rank", "?")}  '
        f'{_ts(user_info.get("grand_arena_time"), "%Y/%m/%d")}'
    )

    support = support_map(data)
    lines.append('')
    lines.append('【支援】')
    for key, position, label in SUPPORT_SLOTS:
        item = support.get((key, position))
        lines.append(f'{label}：{_support_text(item, name_of, name_filt)}')

    talent_quest = quest_info.get('talent_quest')
    if not isinstance(talent_quest, (list, tuple)):
        talent_quest = []
    knight_exp = _as_int(user_info.get('princess_knight_rank_total_exp'))
    talent_parts = []
    for talent in talent_quest:
        if not isinstance(talent, dict):
            continue
        talent_id = _as_int(talent.get('talent_id'), default=None)
        label = TALENT_NAMES.get(talent_id)
        if label is None:
            continue
        talent_parts.append(
            f'{label} {talent_quest_progress(talent.get("clear_count"))}')

    if talent_parts or knight_exp:
        lines.append('')
        if talent_parts:
            lines.append('【深域】' + '  '.join(talent_parts))
        else:
            lines.append('【深域】')
        lines.append(f'公主骑士：经验 {knight_exp}  '
                     f'RANK {query_knight_exp_rank(knight_exp)}')

    viewer_id = user_info.get('viewer_id')
    if viewer_id:
        lines.append('')
        lines.append(f'viewer_id：{spaced(3, str(viewer_id))}')

    return '\n'.join(lines)
