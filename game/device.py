'''
设备指纹：首次启动时随机生成，持久化到运行时状态目录下的 device.json。

为什么要这么做：
本仓库原来的 DEVICE-ID / imei / udid / android_id / mac / buvid 全是硬编码常量，
所有部署共用同一套指纹。B 站按设备封禁时（/tool/sdk_login 返回
{'status': 3, 'title': '账号受限', 'message': '该设备已封禁: <DEVICE-ID>'}）
封掉的就是这个常量 id，等于一个部署被封 => 所有部署一起被封。

注意：device.json 一旦生成就不要再删，否则每次启动都是“新设备”，
反而更容易触发风控。同样的指纹会同时用于游戏侧请求头和 SDK 登录请求体。

路径由调用方注入（configure(state_dir)）：插件目录是 git 工作区，不能在里写
状态文件，所以设备指纹存在 ~/.hoshino/pcr_query/ 下（见 game/state.py）。
'''
import json
from base64 import b64encode
from os import makedirs, urandom
from os.path import exists, join
from random import choice, randint
from secrets import token_hex

# 由 configure() 注入；没注入之前不碰任何文件
device_config = None

# (DEVICE-NAME, Build.MODEL, GPU, PLATFORM-OS-VERSION)
_PROFILES = [
    ('OPPO PCRT00', 'PCRT00', 'Adreno (TM) 640',
     'Android OS 9 / API-28 (PKQ1.181203.001/rel.se.infra.20200612.100533)'),
    ('Xiaomi MI 8', 'MI 8', 'Adreno (TM) 630',
     'Android OS 10 / API-29 (QQ3A.200805.001/rel.se.infra.20200612.100533)'),
    ('HUAWEI EML-AL00', 'EML-AL00', 'Mali-G72 MP18',
     'Android OS 9 / API-28 (HUAWEIEML-AL00/rel.se.infra.20200612.100533)'),
    ('vivo NEX A', 'NEX A', 'Adreno (TM) 630',
     'Android OS 8.1.0 / API-27 (OPM1.171019.011/rel.se.infra.20200612.100533)'),
    ('samsung SM-G9600', 'SM-G9600', 'Adreno (TM) 630',
     'Android OS 10 / API-29 (QP1A.190711.020/rel.se.infra.20200612.100533)'),
    ('OPPO PBEM00', 'PBEM00', 'Adreno (TM) 630',
     'Android OS 10 / API-29 (QKQ1.190918.001/rel.se.infra.20200612.100533)'),
]

# SDK 登录请求体里 dp 是屏幕分辨率，跟着机型走比较自然
_DPS = ['1080*1920', '1080*2248', '1080*2316', '1440*2960', '720*1520']


def _imei() -> str:
    return ''.join(choice('0123456789') for _ in range(15))


def _mac() -> str:
    return ':'.join(''.join(choice('0123456789ABCDEF') for _ in range(2)) for _ in range(6))


def _buvid() -> str:
    return 'XZA' + token_hex(16).upper()


def _generate() -> dict:
    name, model, gpu, os_ver = choice(_PROFILES)
    buvid = _buvid()
    return {
        # 游戏侧请求头（pcrclient.defaultHeaders）
        'DEVICE-ID': token_hex(16),
        'DEVICE-NAME': name,
        'GRAPHICS-DEVICE-NAME': gpu,
        'PLATFORM-OS-VERSION': os_ver,
        # SDK 侧请求体（bsgamesdk 的 modolrsa / modollogin / modolcaptch）
        'sdk': {
            'imei': _imei(),
            'udid': b64encode(urandom(23)).decode(),
            'android_id': token_hex(8),
            'mac': _mac(),
            'cur_buvid': buvid,
            'old_buvid': buvid,
            'model': model,
            'dp': choice(_DPS),
        },
    }


def load() -> dict:
    if exists(device_config):
        try:
            with open(device_config, encoding='utf-8') as fp:
                ident = json.load(fp)
            if isinstance(ident, dict) and ident.get('DEVICE-ID') and ident.get('sdk'):
                return ident
            print(f'device: {device_config} 内容不完整，将重新生成')
        except Exception as e:
            print(f'device: {device_config} 读取失败（{e}），将重新生成')
    ident = _generate()
    with open(device_config, 'w', encoding='utf-8') as fp:
        json.dump(ident, fp, indent=4, ensure_ascii=False)
    print(f'device: 已生成新的设备指纹 {device_config} (DEVICE-ID={ident["DEVICE-ID"]})')
    return ident


IDENTITY = {}


def configure(state_dir_path) -> dict:
    '''指定运行时状态目录，加载或生成 device.json，返回设备指纹。

    同一个目录重复调用只读一次文件：查询很频繁，别每次都解析 JSON。
    '''
    global device_config, IDENTITY
    target = join(state_dir_path, 'device.json')
    if IDENTITY and target == device_config:
        return IDENTITY
    makedirs(state_dir_path, exist_ok=True)
    device_config = target
    IDENTITY = load()
    return IDENTITY


def apply_sdk(data: dict) -> dict:
    '''把设备指纹写进 SDK 登录请求体（就地修改并返回）。'''
    data.update(IDENTITY.get('sdk') or {})
    return data
