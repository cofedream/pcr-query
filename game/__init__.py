# -*- coding: utf-8 -*-
'''游戏登录栈：pcrclient / bsgamesdk / rsacr / 设备指纹 / 异步 HTTP 包装。

为什么一个查询插件里要装一整套游戏登录：账号详情的每一个字段都只能从
/profile/get_profile 拿，而这个接口要求先走一遍 B 站 SDK 登录、带一套固定的
设备指纹、必要时还要过二次验证。这五个模块就是那套栈，行为原样保留，
只把四件事改成从入口注入：

    配置从哪来 → config.json 的 game 段（game/config.py）
    状态写哪去 → ~/.hoshino/pcr_query/（game/state.py）
    出事通知谁 → notify 回调（入口私聊 SUPERUSERS）
    验证码怎么解 → make_captcha_verifier 组出来的回调（game/captcha.py：
                   自动过码 → 私聊超管要 validate → 等 /pcrval 回填）

本包**不 import hoshino / nonebot**：账号密码由入口读出来传进来，通知与过码
都是回调，所以它能脱离 bot 单独跑（自检脚本、抓 fixture 都用得上）。

延迟导入的取舍：pcrclient 一 import 就要 msgpack / pycryptodome / dateutil，
缺任何一个插件都起不来。所以 ApiException 与 make_client 都走延迟导入 ——
没装依赖时插件照样加载、查公会照常可用，只有真去查账号详情才会报缺依赖。
'''
from . import captcha, state
from .config import DEFAULT_CHANNEL, DEFAULT_PLATFORM

DEFAULT_STATE_DIR = state.DEFAULT_STATE_DIR
DEFAULT_VERSION = state.DEFAULT_VERSION
# DEFAULT_PLATFORM / DEFAULT_CHANNEL 由 config.py 管（默认值的唯一出处）

__all__ = ['make_client', 'make_captcha_verifier', 'ApiException',
           'DEFAULT_STATE_DIR', 'DEFAULT_VERSION', 'DEFAULT_PLATFORM',
           'DEFAULT_CHANNEL']


async def _default_notify(message):
    '''入口没注入通知回调时（自检脚本），登录错误只打到标准输出。

    不返回条数，所以过码链会把它当成「没人收到」：宁可干净地失败，也不让
    没人能回填的登录在后台空等 10 分钟。
    '''
    print(f'pcr_query: {message}')


def make_captcha_verifier(notify, slot=None, solver=None, log=None):
    '''构造二次验证的过码回调：自动过码 → 私聊超管 → 等 /pcrval 回填。

    slot 由入口持有：同一个对象既用于「等码期间新查询立刻失败」的判断，也用
    于 /pcrval 的回填。notify 需返回成功发出的条数（0 = 没人收得到）。
    '''
    verifier = captcha.CaptchaVerifier(notify, slot, solver=solver, log=log)

    async def callback(gt, challenge, gt_user_id):
        try:
            return await verifier(gt, challenge, gt_user_id)
        except captcha.CaptchaError as e:
            # pcrclient 只把 ApiException 原样上抛，别的异常会被当成「重登再试」：
            # 于是「等验证码超时」会被重试 5 次、白等 50 分钟。
            from .pcrclient import ApiException  # 延迟导入，见模块头
            raise ApiException(f'二次验证未通过：{e}', -1)

    return callback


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

    notify = notify or _default_notify
    bsdk = client_module.bsdkclient(
        {
            'account': account,
            'password': password,
            'platform': platform,
            'channel': channel,
        },
        captcha_verifier or make_captcha_verifier(notify),
        notify,
    )
    return client_module.pcrclient(bsdk)


def __getattr__(name):
    '''延迟暴露 ApiException：它住在 pcrclient 里，而 pcrclient 要第三方依赖。'''
    if name == 'ApiException':
        from .pcrclient import ApiException
        return ApiException
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
