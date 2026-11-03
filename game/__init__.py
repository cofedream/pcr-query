# -*- coding: utf-8 -*-
'''游戏登录栈：pcrclient / bsgamesdk / rsacr / 设备指纹 / 异步 HTTP 包装。

为什么一个查询插件里要装一整套游戏登录：账号详情的每一个字段都只能从
/profile/get_profile 拿，而这个接口要求先走一遍 B 站 SDK 登录、带一套固定的
设备指纹、必要时还要过二次验证。这五个模块就是那套栈，行为原样保留，
只把四件事改成从入口注入：

    配置从哪来 → config.json 的 game 段（game/config.py）
    状态写哪去 → ~/.hoshino/pcr_query/（game/state.py）
    出事通知谁 → notify 回调（入口私聊 SUPERUSERS）
    验证码怎么解 → captcha_verifier 回调（本 ticket 只有占位实现）

本包**不 import hoshino / nonebot**：账号密码由入口读出来传进来，通知与过码
都是回调，所以它能脱离 bot 单独跑（自检脚本、抓 fixture 都用得上）。

延迟导入的取舍：pcrclient 一 import 就要 msgpack / pycryptodome / dateutil，
缺任何一个插件都起不来。所以 ApiException 与 make_client 都走延迟导入 ——
没装依赖时插件照样加载、查公会照常可用，只有真去查账号详情才会报缺依赖。
'''
from . import state

DEFAULT_STATE_DIR = state.DEFAULT_STATE_DIR
DEFAULT_VERSION = state.DEFAULT_VERSION
DEFAULT_PLATFORM = 2  # 2 = Android
DEFAULT_CHANNEL = 1   # 1 = B 站官服

__all__ = ['make_client', 'ApiException', 'DEFAULT_STATE_DIR',
           'DEFAULT_VERSION', 'DEFAULT_PLATFORM', 'DEFAULT_CHANNEL']


async def _default_notify(message):
    '''入口没注入通知回调时（自检脚本），登录错误只打到标准输出。'''
    print(f'pcr_query: {message}')


async def placeholder_captcha_verifier(gt, challenge, gt_user_id):
    '''二次验证的占位实现：本 ticket 撞上过码就干净地失败。

    TODO(ticket 02)：整份替换成「自动过码 → 在线链接私聊超管 → /pcrval 回填」。
    外面只通过 make_client 的 captcha_verifier 参数传回调，别处不要直接引用它。
    '''
    from .pcrclient import ApiException  # 延迟导入，见模块头
    raise ApiException('这个账号需要二次验证，本插件还没接上过码（下一步才做）', -1)


def make_client(account, password, platform=DEFAULT_PLATFORM,
                channel=DEFAULT_CHANNEL, state_dir=None, notify=None,
                captcha_verifier=None):
    '''按 config.json 的 game 段构造一个游戏客户端。

    只做本地准备（建状态目录、加载设备指纹与游戏版本），**不发任何网络请求**：
    第一次 login() / 查询时才真正登录，所以这里不需要也没有「登录」指令。
    '''
    from . import pcrclient as client_module  # 延迟导入，见模块头

    paths = state.prepare(state_dir)
    client_module.configure(paths)

    bsdk = client_module.bsdkclient(
        {
            'account': account,
            'password': password,
            'platform': platform,
            'channel': channel,
        },
        captcha_verifier or placeholder_captcha_verifier,
        notify or _default_notify,
    )
    return client_module.pcrclient(bsdk)


def __getattr__(name):
    '''延迟暴露 ApiException：它住在 pcrclient 里，而 pcrclient 要第三方依赖。'''
    if name == 'ApiException':
        from .pcrclient import ApiException
        return ApiException
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
