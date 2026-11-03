# -*- coding: utf-8 -*-
'''查公会：自建一份「公会总表」缓存，本地做子串搜索。

游戏内接口只做名字前缀匹配、官方工具箱只做精确全名匹配，都搜不到片段
（例如「事务所」搜不到「807事务所」），所以这里每天把全服会战榜单落库，
再用 SQLite LIKE 做本地搜索。

配置见插件目录下的 config.json：
    "clan_index": {"sessdata": "...", "hour": 6, "minute": 10}
sessdata 填**原始值**（不要自己 urlencode，编码由 bili_api 负责）。
'''
import json
import os

from hoshino import Service, priv

from .clan.store import ClanIndexStore

sv_help = '''
[查公会 关键词] 按公会名搜索，支持片段（别名：搜公会 / 公会查询；最多显示 20 个）
[查公会 名次] 按名次查公会，如：查公会 220
[刷新公会总表] 手动刷新公会总表缓存（别名：更新公会总表；仅限主人，约 2 分钟）
'''.strip()

sv = Service('查公会', help_=sv_help, bundle='pcr查询')

store = ClanIndexStore()

DEFAULT_HOUR = 6
DEFAULT_MINUTE = 10

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'config.json')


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


@sv.on_prefix('查公会', '搜公会', '公会查询')
async def query_clan(bot, ev):
    keyword = ev.message.extract_plain_text().strip()
    if not keyword:
        await bot.finish(
            ev, '用法：查公会 <关键词或名次>\n例如：查公会 事务所 / 查公会 220')

    info = store.latest_info()
    if info['row_count'] == 0:
        await bot.finish(ev, '公会总表还没建立，等着主人跑一次【刷新公会总表】')

    # TODO(04): 接入 by_rank / search / count_matches，按参考实现输出结果
    await bot.finish(ev, '公会总表查询功能尚未接入，暂时无法搜索')


@sv.on_prefix('刷新公会总表', '更新公会总表')
async def refresh_clan_index_cmd(bot, ev):
    if not priv.check_priv(ev, priv.SUPERUSER):
        await bot.finish(ev, '抱歉，只有主人才能刷新公会总表')
    if not load_clan_config()['sessdata']:
        await bot.finish(ev, '还没有配置 SESSDATA，请在 config.json 的 '
                             'clan_index.sessdata 里填写后再试')
    # TODO(03): 回执「开始刷新…」并在后台跑刷新流程（互斥 + 任务强引用）
    await bot.finish(ev, '公会总表刷新功能尚未接入，暂时无法刷新')
