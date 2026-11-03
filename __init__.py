# -*- coding: utf-8 -*-
'''查公会：自建一份「公会总表」缓存，本地做子串搜索。

游戏内接口只做名字前缀匹配、官方工具箱只做精确全名匹配，都搜不到片段
（例如「事务所」搜不到「807事务所」），所以这里每天把全服会战榜单落库，
再用 SQLite LIKE 做本地搜索。

配置见插件目录下的 config.json：
    "clan_index": {"sessdata": "...", "hour": 6, "minute": 10}
sessdata 填**原始值**（不要自己 urlencode，编码由 bili_api 负责）。
'''
import asyncio
import json
import os
import random
import time

import hoshino
from hoshino import Service, priv

from .clan import bili_api
from .clan.bili_api import ClanApiError
from .clan.notify import first_superuser
from .clan.store import ClanIndexStore

sv_help = '''
[查公会 关键词] 按公会名搜索，支持片段（别名：搜公会 / 公会查询；最多显示 20 个）
[查公会 名次] 按名次查公会，如：查公会 220
[刷新公会总表] 手动刷新公会总表缓存（别名：更新公会总表；仅限主人，约 2 分钟）
'''.strip()

sv = Service('查公会', help_=sv_help, bundle='pcr查询')

store = ClanIndexStore()

MAX_HITS = 20
PAGE_INTERVAL = 0.25  # 翻页限速，约 300 页 / 2 分钟
FETCH_RETRIES = 3
DEFAULT_HOUR = 6
DEFAULT_MINUTE = 10

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'config.json')

_lock = asyncio.Lock()
_refreshing = False
_bg_tasks = set()  # 保住后台任务的强引用，避免被 GC 掉


def _read_config():
    '''读取插件目录下的 config.json；文件缺失或损坏时返回空 dict。'''
    if not os.path.exists(CONFIG_PATH):
        return {}
    try:
        with open(CONFIG_PATH, encoding='utf-8') as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        sv.logger.warning(
            f'读取 config.json 失败，相关配置回退为默认值: {type(e).__name__} {e}')
        return {}


def _int_in_range(value, default, low, high):
    try:
        value = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return value if low <= value <= high else default


def load_clan_config():
    '''只暴露 sessdata / hour / minute，非法值回退默认。'''
    cfg = _read_config()
    raw = cfg.get('clan_index') if isinstance(cfg, dict) else None
    if not isinstance(raw, dict):
        raw = {}
    sessdata = raw.get('sessdata')
    if not isinstance(sessdata, str):
        sessdata = ''
    return {
        'sessdata': sessdata.strip(),
        'hour': _int_in_range(raw.get('hour'), DEFAULT_HOUR, 0, 23),
        'minute': _int_in_range(raw.get('minute'), DEFAULT_MINUTE, 0, 59),
    }


def _format_row(index, row):
    leader = row.get('leader_name') or '未知'
    damage = row.get('damage')
    score = f'{damage / 1e8:.1f}亿' if damage else '未知'
    return (f"{index}. {row['clan_name']}   第{row['rank']}名   "
            f'会长：{leader}   {score}')


def _as_rank(keyword):
    '''纯数字关键词按名次查；'²' 这类 isdigit 为真但 int() 会炸的退回关键词搜索。'''
    if not keyword.isdigit():
        return None
    try:
        return int(keyword)
    except ValueError:
        return None


async def _notify_admin(text):
    '''私聊超管列表里的第一个 QQ；没超管 / 没 bot / 发送失败都只记日志。'''
    qq = first_superuser(getattr(hoshino.config, 'SUPERUSERS', None))
    if qq is None:
        sv.logger.warning(f'没有配置超级管理员（SUPERUSERS），无法私聊：{text}')
        return
    try:
        self_ids = list(hoshino.get_self_ids())
        if not self_ids:
            sv.logger.warning(f'没有已连接的 bot 账号，无法私聊超管 {qq}：{text}')
            return
        await hoshino.get_bot().send_private_msg(
            self_id=random.choice(self_ids), user_id=qq, message=text)
    except Exception as e:  # 私聊失败不能影响刷新流程
        sv.logger.warning(f'私聊管理员失败：{type(e).__name__} {e}')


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
    '''执行一次日更；返回给用户/日志看的一句话。'''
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
    keyword = ev.message.extract_plain_text().strip()
    if not keyword:
        await bot.finish(
            ev, '用法：查公会 <关键词或名次>\n例如：查公会 事务所 / 查公会 220')

    info = store.latest_info()
    if info['row_count'] == 0:
        await bot.finish(ev, '公会总表还没建立，等着主人跑一次【刷新公会总表】')

    battle_name = info['battle_name'] or info['battle_id']
    total = info['row_count']
    rank = _as_rank(keyword)

    if rank is not None:
        row = store.by_rank(rank)
        if row is None:
            await bot.finish(
                ev, f'公会总表里没有第 {rank} 名的记录（共 {total} 个公会）')
        rows = [row]
        header = (f'【查公会 {keyword}】第{row["rank"]}名 / '
                  f'共 {total} 个公会（{battle_name}）')
    else:
        rows = store.search(keyword, limit=MAX_HITS)
        if not rows:
            await bot.finish(
                ev,
                f'没找到名字含「{keyword}」的公会。'
                f'本表收录的是参加过 {battle_name} 的 {total} 个公会，'
                f'从没打过会战的公会不在里面。')
        # 命中数单独 COUNT：拿 len(rows) 当总数会把「刚好 20 个」误报成被截断
        hits = store.count_matches(keyword)
        header = (f'【查公会 {keyword}】命中 {hits} 个 / '
                  f'共 {total} 个公会（{battle_name}）')
        if hits > MAX_HITS:
            header += f'（只显示前 {MAX_HITS} 个）'

    lines = [header, '']
    lines.extend(_format_row(i, row) for i, row in enumerate(rows, 1))
    await bot.finish(ev, '\n'.join(lines))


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



# 日更：hour / minute 在启动时从 config.json 读取（改动后需重启才生效）
_cron = load_clan_config()


@sv.scheduled_job('cron', hour=_cron['hour'], minute=_cron['minute'])
async def refresh_clan_index_scheduled():
    await refresh_clan_index()
