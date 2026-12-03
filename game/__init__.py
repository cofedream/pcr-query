# -*- coding: utf-8 -*-
'''详细查询的游戏入口：账号配置 + 设备指纹 + pcr_client 客户端。

登录协议、B 站 SDK 登录、版本自更新、`/profile/get_profile` 的响应模型都由
pcr-account 的 ``pcr_client`` 提供；本包只保留 pcr-query 独有的部分：

    账号从哪来 → config.json 的 game 段（game/config.py）
    状态写哪去 → ~/.hoshino/pcr_query/（game/state.py）
    设备指纹   → game/device.py，首次生成后持久化
    出事通知谁 → notify 回调（入口私聊 SUPERUSERS）

``pcr_client`` 走延迟 import：没装 msgpack / pycryptodome 等游戏依赖时，
插件照样加载、查公会照常可用，只有真去查账号详情才会报缺依赖。
'''
from . import state
from .client import QueryClient
from .config import DEFAULT_CHANNEL, DEFAULT_PLATFORM

DEFAULT_STATE_DIR = state.DEFAULT_STATE_DIR
DEFAULT_VERSION = state.DEFAULT_VERSION

__all__ = ['make_client', 'ApiException', 'QueryClient',
           'DEFAULT_STATE_DIR', 'DEFAULT_VERSION', 'DEFAULT_PLATFORM',
           'DEFAULT_CHANNEL']


def make_client(account, password, platform=DEFAULT_PLATFORM,
                channel=DEFAULT_CHANNEL, state_dir=None, notify=None,
                qq_id=0):
    '''按 config.json 的 game 段构造一个查询客户端。

    只做本地准备（建状态目录、加载设备指纹与游戏版本），**不发任何网络请求**：
    第一次 get_profile() / login() 时才真正登录。
    '''
    return QueryClient(
        account,
        password,
        platform,
        channel,
        state_dir=state_dir,
        notify=notify,
        qq_id=qq_id,
    )


def __getattr__(name):
    '''延迟暴露 ApiException：它住在 pcr_client 里，而 pcr_client 要第三方依赖。'''
    if name == 'ApiException':
        from pcr_client import ApiException
        return ApiException
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
