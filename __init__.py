# -*- coding: utf-8 -*-
'''查公会：自建一份「公会总表」缓存，本地做子串搜索与名次查询。

游戏内接口只做名字前缀匹配、官方工具箱只做精确全名匹配，都搜不到片段
（例如「事务所」搜不到「807事务所」），所以这里在会战期间把全服会战榜单
落库，再用 SQLite LIKE 做本地搜索。

调度不全年跑：只在会战窗口内（本月倒数第六天 ~ 次月 11 日）每天 05:10
抓一次，窗口的来历见 clan/window.py。

配置见插件目录下的 config.json：
    "clan_index": {"sessdata": "..."}
sessdata 填**原始值**（不要自己 urlencode，编码由 bili_api 负责）。
'''
import asyncio
import datetime
import json
import os
import random
import time

import hoshino
from hoshino import Service, priv

from .clan import bili_api, window
from .clan.bili_api import ClanApiError
from .clan.store import ClanIndexStore
from .game import make_client
from .game.config import DEFAULT_CONFIG_PATH, load_game_config
from .profile.message import image_message, text_message
from .profile.text import generate_profile_text

sv_help = '''
[查公会 关键词] 按公会名搜索，支持片段（别名：搜公会 / 公会查询；最多显示 20 个）
[查排名 名次] 按名次查公会，如：查排名 200（别名：查名次）
[刷新公会总表] 手动刷新公会总表缓存（别名：更新公会总表；仅限主人，约 2 分钟）
'''.strip()

sv = Service('查公会', help_=sv_help, bundle='pcr查询')

store = ClanIndexStore()

MAX_HITS = 20
PAGE_INTERVAL = 0.25  # 翻页限速，约 300 页 / 2 分钟
FETCH_RETRIES = 3
# 会战期间每天这个时刻抓一次：官方 05:00 生成日快照，留 10 分钟等它落地
REFRESH_HOUR = 5
REFRESH_MINUTE = 10

_lock = asyncio.Lock()
_refreshing = False
_bg_tasks = set()  # 保住后台任务的强引用，避免被 GC 掉


def _read_config():
    '''读取插件目录下的 config.json；文件缺失或损坏时返回空 dict。'''
    if not os.path.exists(DEFAULT_CONFIG_PATH):
        return {}
    try:
        with open(DEFAULT_CONFIG_PATH, encoding='utf-8') as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        sv.logger.warning(
            f'读取 config.json 失败，相关配置回退为默认值: {type(e).__name__} {e}')
        return {}


def load_clan_config():
    '''只暴露 sessdata；不是字符串时回退空串。'''
    cfg = _read_config()
    raw = cfg.get('clan_index') if isinstance(cfg, dict) else None
    if not isinstance(raw, dict):
        raw = {}
    sessdata = raw.get('sessdata')
    if not isinstance(sessdata, str):
        sessdata = ''
    return {'sessdata': sessdata.strip()}


def _today():
    '''调度与 updated_at 都按服务器本地时区算，两边不能各用一套。'''
    return datetime.datetime.now().date()


def _format_row(index, row):
    leader = row.get('leader_name') or '未知'
    damage = row.get('damage')
    score = f'{damage / 1e8:.1f}亿' if damage else '未知'
    return (f"{index}. {row['clan_name']}   第{row['rank']}名   "
            f'会长：{leader}   {score}')


def _as_rank(text):
    '''把「查排名」的输入解析成名次；'²' 这类 isdigit 为真但 int() 会炸的返回 None。'''
    if not text.isdigit():
        return None
    try:
        return int(text)
    except ValueError:
        return None


async def _send_private(qqs, text):
    '''逐个私聊给定的 QQ，返**成功发出去的条数**（0 = 没人收得到）。

    单个失败不影响其他；没有已连接的 bot 只记一条日志、一条都不发。
    '''
    qqs = list(qqs)
    try:
        self_ids = list(hoshino.get_self_ids())
    except Exception as e:  # 取不到 bot 账号也不能影响刷新 / 过码流程
        sv.logger.warning(f'取已连接的 bot 账号失败，无法私聊：{type(e).__name__} {e}')
        return 0
    if not self_ids:
        sv.logger.warning(f'没有已连接的 bot 账号，无法私聊 {qqs}：{text}')
        return 0
    self_id = random.choice(self_ids)
    sent = 0
    for qq in qqs:
        try:
            await hoshino.get_bot().send_private_msg(
                self_id=self_id, user_id=qq, message=text)
            sent += 1
        except Exception as e:  # 单个超管私聊失败不能影响其他
            sv.logger.warning(f'私聊 {qq} 失败：{type(e).__name__} {e}')
    return sent


async def _notify_admin(text):
    '''私聊超管列表里的第一个 QQ；没超管 / 没 bot / 发送失败都只记日志。'''
    qqs = list(getattr(hoshino.config, 'SUPERUSERS', None) or ())[:1]
    if not qqs:
        sv.logger.warning(f'没有配置超级管理员（SUPERUSERS），无法私聊：{text}')
        return
    await _send_private(qqs, text)


async def _fetch_page(sessdata, battle_id, ranking_time, page):
    '''取一页榜单；失败最多重试 3 次（退避 1/2/4 秒），-101 直接上抛。'''
    delay = 1
    for attempt in range(FETCH_RETRIES + 1):
        try:
            return await asyncio.to_thread(
                bili_api.ranking_page, sessdata, battle_id, ranking_time, page)
        except ClanApiError as e:
            if e.code == -101 or attempt >= FETCH_RETRIES:
                raise
            sv.logger.warning(
                f'公会总表第 {page} 页获取失败（{e}），{delay} 秒后重试')
            await asyncio.sleep(delay)
            delay *= 2


async def _refresh_from_api(sessdata):
    battles = await asyncio.to_thread(bili_api.battle_list, sessdata)
    if not battles:
        return '没有查到任何会战记录，公会总表未更新'

    # clan_battle_list 的 id 是字符串，ranking_time_range 的 battle_id 是 int
    latest = max(battles, key=lambda b: int(b.get('id') or 0))
    battle_id = str(latest.get('id') or '')
    battle_name = str(latest.get('name') or battle_id)
    if not battle_id:
        return '会战届次数据异常（缺少 battle_id），公会总表未更新'

    times = await asyncio.to_thread(
        bili_api.ranking_times, sessdata, battle_id)
    if not times:
        return f'{battle_name} 还没有榜单快照，公会总表未更新'
    # 文档说倒序返回，这里再排一次，避免依赖服务端顺序
    times = sorted(times,
                   key=lambda t: str(t.get('ranking_time') or ''),
                   reverse=True)
    ranking_time = str(times[0].get('ranking_time') or '')
    if not ranking_time:
        return f'{battle_name} 的快照时间异常，公会总表未更新'

    # 幂等：同一届、同一快照已经抓过就不再抓
    meta = store.get_meta()
    if (meta.get('battle_id') == battle_id
            and meta.get('ranking_time') == ranking_time):
        count = store.total()
        # 上次可能在「写完 meta、还没来得及 prune」时退出，这里顺带清一下
        store.prune(battle_id, ranking_time)
        sv.logger.info(
            f'公会总表已是最新：{battle_name} {ranking_time}（{count} 个公会）')
        return f'公会总表已经是最新的了（{battle_name} {ranking_time}，共 {count} 个公会）'

    page = 1
    total = 0
    while True:
        data = await _fetch_page(sessdata, battle_id, ranking_time, page)
        rows = data.get('ranking_list') or []
        if not rows:  # 空页即结束（此时 has_next_page 是 null，不能拿它判断）
            break
        total += store.upsert_page(battle_id, battle_name, ranking_time, rows)
        page += 1
        await asyncio.sleep(PAGE_INTERVAL)

    if total == 0:
        return f'{battle_name} 的榜单是空的，公会总表未更新'

    # meta 最后写：抓一半失败时旧表仍然可用，也不会把残缺数据当成本届结果
    store.set_meta(
        battle_id=battle_id,
        battle_name=battle_name,
        ranking_time=ranking_time,
        row_count=total,
        updated_at=time.strftime('%Y-%m-%d %H:%M:%S'),
    )
    removed = store.prune(battle_id, ranking_time)
    sv.logger.info(f'公会总表已更新：{battle_name} {ranking_time} {total} 个公会'
                   + (f'（清掉旧数据 {removed} 行）' if removed else ''))
    return f'公会总表已更新：{battle_name} {ranking_time}，共 {total} 个公会'


async def refresh_clan_index():
    '''执行一次刷新；返回给用户/日志看的一句话。'''
    global _refreshing

    if _refreshing:
        return '正在刷新，别催'

    async with _lock:
        if _refreshing:
            return '正在刷新，别催'
        _refreshing = True
        try:
            cfg = load_clan_config()
            if not cfg['sessdata']:
                sv.logger.warning(
                    '公会总表未更新：config.json 里的 clan_index.sessdata 为空')
                return ('还没有配置 SESSDATA，公会总表未更新。'
                        '请在 config.json 的 clan_index.sessdata 里填写后再试')
            try:
                return await _refresh_from_api(cfg['sessdata'])
            except ClanApiError as e:
                if e.code == -101:
                    text = ('SESSDATA 已过期，公会总表停止更新，'
                            '请更新 config.json 里的 clan_index.sessdata')
                    sv.logger.error(text)
                    await _notify_admin(text)
                    return f'刷新失败：{text}'
                sv.logger.error(f'公会总表刷新失败：{e}')
                return f'刷新失败：接口返回 {e.code} {e.message}'
            except Exception as e:
                sv.logger.exception(
                    f'公会总表刷新失败：{type(e).__name__} {e}')
                return f'刷新失败：{type(e).__name__}（详情见日志）'
        finally:
            _refreshing = False


async def _refresh_and_report(bot, ev):
    try:
        result = await refresh_clan_index()
    except Exception as e:  # refresh_clan_index 已经兜底，这里只是最后一道保险
        sv.logger.exception(f'公会总表刷新异常：{type(e).__name__} {e}')
        result = f'刷新失败：{type(e).__name__}（详情见日志）'
    try:
        await bot.send(ev, result)
    except Exception as e:
        sv.logger.warning(f'发送公会总表刷新结果失败：{type(e).__name__} {e}')


@sv.on_prefix('查公会', '搜公会', '公会查询')
async def query_clan(bot, ev):
    '''只按公会名搜：纯数字也只是普通关键词，名次走【查排名】。'''
    keyword = ev.message.extract_plain_text().strip()
    if not keyword:
        await bot.finish(
            ev, '用法：查公会 <关键词>\n例如：查公会 事务所\n'
                '要按名次查请用：查排名 200')

    info = store.latest_info()
    if info['row_count'] == 0:
        await bot.finish(ev, '公会总表还没建立，等着主人跑一次【刷新公会总表】')

    battle_name = info['battle_name'] or info['battle_id']
    total = info['row_count']

    rows = store.search(keyword, limit=MAX_HITS)
    if not rows:
        msg = (f'没找到名字含「{keyword}」的公会。'
               f'本表收录的是参加过 {battle_name} 的 {total} 个公会，'
               f'从没打过会战的公会不在里面。')
        # 纯数字关键词多半是想查名次，零命中时把人引到【查排名】
        if _as_rank(keyword) is not None:
            msg += f'\n要按名次查请用：查排名 {keyword}'
        await bot.finish(ev, msg)

    # 命中数单独 COUNT：拿 len(rows) 当总数会把「刚好 20 个」误报成被截断
    hits = store.count_matches(keyword)
    header = (f'【查公会 {keyword}】命中 {hits} 个 / '
              f'共 {total} 个公会（{battle_name}）')
    if hits > MAX_HITS:
        header += f'（只显示前 {MAX_HITS} 个）'

    lines = [header, '']
    lines.extend(_format_row(i, row) for i, row in enumerate(rows, 1))
    await bot.finish(ev, '\n'.join(lines))


@sv.on_prefix('查排名', '查名次')
async def query_clan_rank(bot, ev):
    '''只按名次取一行：非数字输入回到用法，不退化去搜名字。'''
    text = ev.message.extract_plain_text().strip()
    rank = _as_rank(text)
    if rank is None:
        await bot.finish(
            ev, '用法：查排名 <名次>\n例如：查排名 200\n'
                '要按公会名搜请用：查公会 事务所')

    info = store.latest_info()
    if info['row_count'] == 0:
        await bot.finish(ev, '公会总表还没建立，等着主人跑一次【刷新公会总表】')

    battle_name = info['battle_name'] or info['battle_id']
    total = info['row_count']

    row = store.by_rank(rank)
    if row is None:
        await bot.finish(
            ev, f'公会不存在：公会总表里没有第 {rank} 名（共 {total} 个公会）')

    header = (f'【查排名 {text}】第{row["rank"]}名 / '
              f'共 {total} 个公会（{battle_name}）')
    await bot.finish(ev, '\n'.join([header, '', _format_row(1, row)]))


@sv.on_prefix('刷新公会总表', '更新公会总表')
async def refresh_clan_index_cmd(bot, ev):
    if not priv.check_priv(ev, priv.SUPERUSER):
        await bot.finish(ev, '抱歉，只有主人才能刷新公会总表')
    if _refreshing:
        await bot.finish(ev, '正在刷新，别催')
    if not load_clan_config()['sessdata']:
        await bot.finish(ev, '还没有配置 SESSDATA，请在 config.json 的 '
                             'clan_index.sessdata 里填写后再试')
    await bot.send(ev, '开始刷新公会总表，约需 2 分钟，完成后会在这里说一声')
    task = asyncio.create_task(_refresh_and_report(bot, ev))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


# 会战期间日更：只在会战窗口内抓，窗口外一个请求都不发。
# 时刻固定 05:10（config 里不再有 hour / minute），窗口的来历见 clan/window.py。
@sv.scheduled_job('cron', hour=REFRESH_HOUR, minute=REFRESH_MINUTE)
async def refresh_clan_index_scheduled():
    today = _today()
    if not window.in_battle_window(today):
        sv.logger.info(f'{today} 不在会战窗口内，跳过公会总表刷新')
        return
    await refresh_clan_index()


# ---------------------------------------------------------------------------
# 详细查询：显式带 viewer_id，查游戏接口里的账号详情
#
# 本插件没有绑定、也没有「登录」指令：凭据来自 config.json 的 game 段，第一次
# 有人查询时自己登录。登录栈与排版在 game/ 与 profile/ 两个包里（都不 import
# hoshino），这里只管指令边界、全局锁，以及把异常翻成人话。
#
# 图片版（profile/card.py）依赖 Pillow，全部延迟 import：没装游戏 / 图片依赖时
# 「查公会」与文字版照常可用。
# ---------------------------------------------------------------------------

detail_help = '''
[详细查询 <uid>] 查询账号详细状态（默认文字版，可配置为图片版）
[详细查询图 <uid>] 图片版：资料卡 + 支援图 + 深域图
[详细查询文字 <uid>] 强制文字版
'''.strip()

sv_detail = Service('详细查询', help_=detail_help, bundle='pcr查询')

USAGE = '用法：详细查询 <13位uid>\n例如：详细查询 1234567890123'
UNCONFIGURED = ('还没有配置游戏账号：请在 config.json 的 game 段填 '
                'account 与 password，填好后再查一次即可')
IMAGE_DEPENDENCY = ('查询出错，图片版需要 Pillow，'
                    '请先安装 requirements.txt 里的依赖')

# 登录与请求共用一把锁：并发查询各自登录会互相顶掉登录态，还更容易撞风控。
_detail_lock = asyncio.Lock()
_detail_client = None
_detail_key = None


async def _notify_superusers(text):
    '''私聊所有超管，返**成功发出去的条数**（0 = 没人收得到）。'''
    qqs = list(getattr(hoshino.config, 'SUPERUSERS', None) or ())
    if not qqs:
        sv_detail.logger.warning(f'没有配置超级管理员（SUPERUSERS），无法私聊：{text}')
        return 0
    return await _send_private(qqs, text)


async def _notify_captcha(qq_id, message):
    '''pcr_client 的过码通知：没人收得到就立刻失败，不要空等。'''
    sent = await _notify_superusers(message)
    if sent == 0:
        raise RuntimeError('没有可用的超管私聊，无法发送过码链接')


def _ensure_client(cfg):
    '''按当前配置取客户端；凭据改过就重建，改完 config.json 的下一条查询即生效。'''
    global _detail_client, _detail_key
    key = (cfg['account'], cfg['password'], cfg['platform'], cfg['channel'])
    if _detail_client is None or _detail_key != key:
        _detail_client = make_client(
            cfg['account'], cfg['password'], cfg['platform'], cfg['channel'],
            notify=_notify_captcha,
        )
        _detail_key = key
    return _detail_client


async def _fetch_profile(cfg, viewer_id):
    '''未登录则先登录，然后取一份 get_profile；全局串行化。'''
    async with _detail_lock:
        client = _ensure_client(cfg)
        return await client.get_profile(viewer_id)


def _detail_mode():
    '''config.json 的 detail_query_mode；坏值回退文字版并留 warning。'''
    from .profile.mode import load_detail_mode
    return load_detail_mode(warn=sv_detail.logger.warning)


def _image_segment(image):
    '''PIL Image -> 一条可以直接发出去的消息段（base64，不落盘）。'''
    from hoshino.typing import MessageSegment
    from hoshino.util import pic2b64
    return str(MessageSegment.image(pic2b64(image)))


async def _finish_with_images(bot, ev, data, viewer_id):
    '''生成并发送 2–3 张图；失败给可读原因，深域图失败只写日志。'''
    try:
        from .profile.card import generate_profile_images
    except ImportError:
        sv_detail.logger.exception('图片版依赖缺失（Pillow）')
        await bot.finish(ev, IMAGE_DEPENDENCY, at_sender=True)
        return

    try:
        images = await generate_profile_images(data)
    except Exception as e:
        sv_detail.logger.exception(
            f'详细查询 {viewer_id} 图片生成失败：{type(e).__name__} {e}')
        await bot.finish(
            ev, f'查询出错，图片生成失败：{type(e).__name__} {e}',
            at_sender=True)
        return

    try:
        segments = [_image_segment(image) for image in images]
    except Exception as e:
        sv_detail.logger.exception(
            f'详细查询 {viewer_id} 图片编码失败：{type(e).__name__} {e}')
        await bot.finish(
            ev, f'查询出错，图片编码失败：{type(e).__name__} {e}',
            at_sender=True)
        return

    # 查询成功不 @ 查询人，只有出错才提醒。图片段之间不插换行：
    # 每张图是独立的消息段，额外的 \n 只会多出一行空白。
    await bot.finish(ev, image_message(segments))


@sv_detail.on_rex(r'^详细查询(图|文字)? ?(\d{13})?$')
async def query_profile(bot, ev):
    '''详细查询：一律显式带 13 位 viewer_id，没有绑定这回事。

    后缀优先级：`图` / `文字` > config.json 的 detail_query_mode > 文字。
    非 13 位的输入（`详细查询 123`、`详细查询 abc`）正则本来就不匹配，
    静默无响应 —— 与旧实现一致，别在这里加兜底回复。
    '''
    match = ev['match']
    suffix = match.group(1)
    viewer_id = match.group(2)

    if viewer_id is None:
        await bot.finish(ev, USAGE)
        return

    cfg = load_game_config(warn=sv_detail.logger.warning)
    if not cfg['configured']:
        await bot.finish(ev, UNCONFIGURED, at_sender=True)
        return

    try:
        data = await _fetch_profile(cfg, viewer_id)
    except Exception as e:
        try:
            from .game import ApiException
        except ImportError:  # 缺 pcr_client 依赖时取不到，当普通异常处理
            ApiException = None
        if ApiException is not None and isinstance(e, ApiException):
            sv_detail.logger.warning(f'详细查询 {viewer_id} 接口报错：{e}')
            await bot.finish(ev, f'查询出错，{e}', at_sender=True)
            return
        sv_detail.logger.exception(
            f'详细查询 {viewer_id} 失败：{type(e).__name__} {e}')
        await bot.finish(ev, f'查询出错，{type(e).__name__} {e}', at_sender=True)
        return

    if suffix == '图':
        mode = 'image'
    elif suffix == '文字':
        mode = 'text'
    else:
        mode = _detail_mode()

    if mode == 'text':
        try:
            body = generate_profile_text(data)
        except Exception as e:  # 排版兜底：图片版有同样的错误边界
            sv_detail.logger.exception(
                f'详细查询 {viewer_id} 文字版生成失败：{type(e).__name__} {e}')
            await bot.finish(
                ev, f'查询出错，文字版生成失败：{type(e).__name__} {e}',
                at_sender=True)
            return
        # 正文首尾不留空行；段落之间的空行由排版层负责，保留。
        await bot.finish(ev, text_message(body))
        return

    await _finish_with_images(bot, ev, data, viewer_id)
