from mmap import ACCESS_COPY
from msgpack import packb, unpackb
from .aiorequests import post
from random import randint
from json import loads
from hashlib import md5
from Crypto.Cipher import AES
from base64 import b64encode, b64decode
from .bsgamesdk import login,captch
from . import state
from asyncio import sleep
from re import search
from datetime import datetime
from dateutil.parser import parse

apiroot = 'https://le1-prod-all-gs-gzlj.bilibiligame.net'
# 游戏版本号与 version.txt 的路径由 configure() 注入：版本文件落在
# ~/.hoshino/pcr_query/ 下（见 game/state.py），插件目录只读。
state_dir = None
config = None
version = state.DEFAULT_VERSION
defaultHeaders = {
    'Accept-Encoding' : 'gzip',
    'User-Agent' : 'Dalvik/2.1.0 (Linux, U, Android 5.1.1, PCRT00 Build/LMY48Z)',
    'X-Unity-Version' : '2018.4.30f1',
    'APP-VER' : version,
    'BATTLE-LOGIC-VERSION' : '4',
    'BUNDLE-VER' : '',
    'DEVICE' : '2',
    'DEVICE-ID' : '',           # 由 device.py 首次启动时生成并持久化
    'DEVICE-NAME' : '',
    'EXCEL-VER' : '1.0.0',
    'GRAPHICS-DEVICE-NAME' : 'Adreno (TM) 640',
    'IP-ADDRESS' : '10.0.2.15',
    'KEYCHAIN' : '',
    'LOCALE' : 'CN',
    'PLATFORM-OS-VERSION' : 'Android OS 5.1.1 / API-22 (LMY48Z/rel.se.infra.20200612.100533)',
    'REGION-CODE' : '',
    'RES-KEY' : 'ab00a0a6dd915a052a2ef7fd649083e5',
    'RES-VER' : '10002200',
    'SHORT-UDID' : '0'
}

# 设备指纹：首次启动生成并写入状态目录的 device.json，之后一直复用。
# 千万别再写回硬编码常量，否则所有部署共用同一台“设备”，会被 B 站一起设备封禁。
# 这几个请求头在 configure() 里按注入的 device.json 填上。
_DEVICE_HEADER_KEYS = ('DEVICE-ID', 'DEVICE-NAME', 'GRAPHICS-DEVICE-NAME',
                       'PLATFORM-OS-VERSION')


def configure(state_paths: dict) -> str:
    '''按运行时状态目录刷新 APP-VER 与设备指纹请求头，返回当前版本号。

    state_paths 来自 game.state.prepare()。必须在创建 pcrclient 实例之前调用：
    实例在 __init__ 里拷贝 defaultHeaders，晚调的改动影响不到已有实例。
    '''
    global state_dir, config, version
    state_dir = state_paths['dir']
    config = state_paths['version']
    version = state_paths.get('game_version') or state.DEFAULT_VERSION
    defaultHeaders['APP-VER'] = version
    identity = state_paths.get('identity') or {}
    for key in _DEVICE_HEADER_KEYS:
        if identity.get(key):
            defaultHeaders[key] = identity[key]
    return version


def parse_version(store_url) -> str:
    '''
    从 data_headers['store_url'] 中提取版本号。
    兼容两种写法：纯版本号 "11.4.0"，以及下载地址 "..._v11.4.0_xxx"
    '''
    if not store_url:
        return ''
    match = search(r'\d+\.\d+\.\d+', str(store_url))
    return match.group(0) if match else ''


# 游戏客户端的 AES-CBC IV。2026-11 国服从 ha4nBYA2APUD6Uv1 换成了 7Fk9Lm3Np8Qr4Sv2，
# IV 只影响第一个分组，所以解密错时会“前半段乱码、后半段正常”这种诡异现象。
IV = b'7Fk9Lm3Np8Qr4Sv2'
LEGACY_IV = b'ha4nBYA2APUD6Uv1'


class ApiException(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code

class bsdkclient:
    '''
        acccountinfo = {
            'account': '',
            'password': '',
            'platform': 2, # indicates android platform
            'channel': 1, # indicates bilibili channel
        }
    '''
    def __init__(self, acccountinfo, captchaVerifier, errlogger):
        self.account = acccountinfo['account']
        self.pwd = acccountinfo['password']
        self.platform = acccountinfo['platform']
        self.channel = acccountinfo['channel']
        self.captchaVerifier = captchaVerifier
        self.errlogger = errlogger
    async def login(self):
        '''走一遍 SDK 登录。

        旧实现是「失败就无限重试」，且每次都私聊超管：群里一次查询会因此永久挂死
        （凭据填错时尤其明显）。这里改成最多试 3 次，失败只通知一次（带最后一次的
        原因），然后带着可读原因抛给当次查询。
        '''
        resp = {}
        for _ in range(3):
            resp = await login(self.account, self.pwd, self.captchaVerifier)
            if resp.get('code') == 0:
                return resp['uid'], resp['access_key']
        message = f"登录失败：{resp.get('message')}（code={resp.get('code')}）"
        await self.errlogger(message)
        raise ApiException(message, resp.get('code'))
        
    
class pcrclient:
    def __init__(self, bsclient: bsdkclient):
        self.viewer_id = 0
        self.bsdk = bsclient

        self.headers = {}
        for key in defaultHeaders.keys():
            self.headers[key] = defaultHeaders[key]

        self.shouldLogin = True
        self.shouldLoginB = True

    async def bililogin(self):
        self.uid, self.access_key = await self.bsdk.login()
        self.platform = self.bsdk.platform
        self.channel = self.bsdk.channel
        self.headers['PLATFORM'] = str(self.platform)
        self.headers['PLATFORM-ID'] = str(self.platform)
        self.headers['CHANNEL-ID'] = str(self.channel)
        self.shouldLoginB = False

    def update_version(self, store_url) -> None:
        '''
        服务器提示 APP-VER 过期时会返回 data_headers['store_url']。
        这里统一拦下来：写入 version.txt、刷新 header，并抛异常让本次请求干净地失败。
        下次请求就会带新版本重试，不需要人工改代码。
        '''
        global version
        new_ver = parse_version(store_url)
        if not new_ver or new_ver == version:
            return
        version = new_ver
        defaultHeaders['APP-VER'] = version
        self.headers['APP-VER'] = version
        if not config:
            # 正常路径不会走到这里：make_client 先 prepare 状态目录再建客户端
            raise ApiException(f"版本已更新:{version}（状态目录未就绪，写不进 version.txt）", 0)
        state.write_version(config, version)
        print(f'pcrclient: 检测到版本更新，APP-VER {new_ver} 已写入 {config}')
        raise ApiException(f"版本已更新:{version}", 0)

    @staticmethod
    def createkey() -> bytes:
        return bytes([ord('0123456789abcdef'[randint(0, 15)]) for _ in range(32)])
    
    @staticmethod
    def add_to_16(b: bytes) -> bytes:
        n = len(b) % 16
        n = n // 16 * 16 - n + 16
        return b + (n * bytes([n]))

    @staticmethod
    def pack(data: object, key: bytes) -> bytes:
        aes = AES.new(key, AES.MODE_CBC, IV)
        return aes.encrypt(pcrclient.add_to_16(packb(data,
            use_bin_type = False
        ))) + key

    @staticmethod
    def encrypt(data: str, key: bytes) -> bytes:
        aes = AES.new(key, AES.MODE_CBC, IV)
        return aes.encrypt(pcrclient.add_to_16(data.encode('utf8'))) + key

    @staticmethod
    def decrypt(data: bytes, iv: bytes = IV):
        data = b64decode(data.decode('utf8'))
        aes = AES.new(data[-32:], AES.MODE_CBC, iv)
        return aes.decrypt(data[:-32]), data[-32:]

    @staticmethod
    def unpack(data: bytes, iv: bytes = IV):
        data = b64decode(data.decode('utf8'))
        aes = AES.new(data[-32:], AES.MODE_CBC, iv)
        dec = aes.decrypt(data[:-32])
        return unpackb(dec[:-dec[-1]],
            strict_map_key = False
        ), data[-32:]

    @staticmethod
    def _load_response(raw: bytes) -> dict:
        '''解密 + 反序列化，IV 变了或服务器直接回明文时都能给出可读的错误。'''
        last_err = None
        for iv in (IV, LEGACY_IV):
            try:
                return pcrclient.unpack(raw, iv)[0]
            except Exception as e:
                last_err = e
        try:
            return loads(raw)
        except Exception:
            raise ApiException(
                f"响应解析失败（{type(last_err).__name__}: {last_err}），"
                f"可能游戏又换了 IV/协议；原文前 120 字节：{raw[:120]!r}", -1)

    async def callapi(self, apiurl: str, request: dict, crypted: bool = True, noerr: bool = False):
        key = pcrclient.createkey()

        try:    
            if self.viewer_id is not None:
                request['viewer_id'] = b64encode(pcrclient.encrypt(str(self.viewer_id), key)) if crypted else str(self.viewer_id)

            raw = await (await post(apiroot + apiurl,
                data = pcrclient.pack(request, key) if crypted else str(request).encode('utf8'),
                headers = self.headers,
                timeout = 10)).content

            response = self._load_response(raw) if crypted else loads(raw)

            data_headers = response['data_headers']

            if 'sid' in data_headers and data_headers["sid"] != '':
                t = md5()
                t.update((data_headers['sid'] + 'c!SID!n').encode('utf8'))
                self.headers['SID'] = t.hexdigest()
            
            if 'request_id' in data_headers:
                self.headers['REQUEST-ID'] = data_headers['request_id']

            if 'viewer_id' in data_headers:
                self.viewer_id = data_headers['viewer_id']
            # 服务器只要返回 store_url 就说明 APP-VER 过期了，不只是 /check/game_start
            self.update_version(data_headers.get('store_url'))
        
            data = response['data']
            if not noerr and 'server_error' in data:
                data = data['server_error']
                print(f'pcrclient: {apiurl} api failed {data}')
                if "store_url" in data_headers:
                    raise ApiException(f"版本自动更新失败：({data['message']})", data['status'])
                raise ApiException(data['message'], data['status'])

            print(f'pcrclient: {apiurl} api called')
            return data
        except:
            self.shouldLogin = True
            raise
    
    async def login(self):
        if self.shouldLoginB:
            await self.bililogin()
        
        if 'REQUEST-ID' in self.headers:
            self.headers.pop('REQUEST-ID')

        while True:
            # noerr 会把 server_error 吞掉变成 KeyError，这里必须是 False
            manifest = await self.callapi('/source_ini/get_maintenance_status?format=json', {}, False)
            if 'maintenance_message' not in manifest:
                break

            try:
                match = search(r'\d\d\d\d-\d\d-\d\d \d\d:\d\d:\d\d', manifest['maintenance_message']).group()
                end = parse(match)
                print(f'server is in maintenance until {match}')
                while datetime.now() < end:
                    await sleep(1)
            except:
                print(f'server is in maintenance. waiting for 60 secs')
                await sleep(60)

        if 'required_manifest_ver' not in manifest:
            raise ApiException(f"获取 manifest 失败，服务器返回：{manifest}", -1)

        ver = manifest['required_manifest_ver']
        print(f'using manifest ver = {ver}')
        self.headers['MANIFEST-VER'] = str(ver)
        lres = await self.callapi('/tool/sdk_login', {
            'uid': str(self.uid),
            'access_key': self.access_key,
            'channel': str(self.channel),
            'platform': str(self.platform)
        })

        retry_times=0
        while retry_times<5:
            retry_times+=1
            if "is_risk" in lres and lres["is_risk"] == 1:
                print(f'pcrclient: sdk_login 风控，返回 {sorted(lres.keys())}')
                #self.shouldLoginB = True
                while True:
                    try:
                        cap=await captch()
                        challenge, gt_user_id, validate = await self.bsdk.captchaVerifier(cap['gt'],cap['challenge'],cap['gt_user_id'])
                        if validate:
                            lres = await self.callapi(
                                "/tool/sdk_login",
                                {
                                    "uid": str(self.uid),
                                    "access_key": self.access_key,
                                    "channel": str(self.channel),
                                    "platform": str(self.platform),
                                    'challenge': challenge,
                                    'validate': validate,
                                    'seccode': validate+"|jordan",
                                    'captcha_type': '1',
                                    'image_token': '',
                                    'captcha_code': '',
                                },
                            )
                            break
                        else:
                            pass
                    except ApiException:
                        # 过码回调认输时必须把错误抛出去：下面那个裸 except 会把任何
                        # 异常当成“重登再试”，凭据/过码没解决就会无限重登，把查询挂死。
                        raise
                    except:
                        self.shouldLoginB = True
                        await self.bililogin()
            else:
                break
        else:
            raise Exception("验证码错误")
        
        gamestart = await self.callapi('/check/game_start', {
            'apptype': 0,
            'campaign_data': '',
            'campaign_user': randint(0, 99999)
        })
        
        if not gamestart['now_tutorial']:
            raise Exception("该账号没过完教程!")

        await self.callapi('/load/index', {
            'carrier': 'OPPO'
        })
        await self.callapi('/home/index', {
            'message_id': 1,
            'tips_id_list': [],
            'is_first': 1,
            'gold_history': 0
        })

        self.shouldLogin = False


