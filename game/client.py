# -*- coding: utf-8 -*-
'''单账号游戏客户端：用 pcr-account 的 pcr_client 承载登录与 get_profile。

这个模块只保留 pcr-query 独有的三件事：

1. 账号来源：`config.json` 的 `game` 段（单账号，不接 per-QQ 账号库）；
2. 设备指纹：`device.json` 里的指纹同时喂给 B 站 SDK 登录和游戏请求头；
3. 会话缓存：已登录的 `BCRClient` 留一份，`access_key` 失效时用帐密重换。

协议、登录、版本自更新、`/profile/get_profile` 的响应模型都在 pcr_client 里。
pcr_client 走延迟 import：没装游戏依赖时，`查公会` 仍然可用，只有真去查账号
详情才会报缺依赖（和旧实现的行为一致）。
'''
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from . import state
from .config import DEFAULT_CHANNEL, DEFAULT_PLATFORM

if TYPE_CHECKING:  # pragma: no cover - 只给类型检查用，运行时不 import
    from pcr_client import BCRClient

# 从 device.json 覆盖到游戏请求头的字段。DEVICE-ID 由 pcr_client 按
# (uid, access_key) 生成；这里用持久化指纹覆盖，避免换设备/被设备封禁。
_DEVICE_HEADER_KEYS = (
    'DEVICE-ID',
    'DEVICE-NAME',
    'GRAPHICS-DEVICE-NAME',
    'PLATFORM-OS-VERSION',
)

# 账号库的服务器编号：B服 0 / 渠道服 1（见 pcr_client.Platform）。
_B_ID = 0
_QU_ID = 1


class QueryClient:
    '''一个账号的查询客户端；登录成功后缓存 ``BCRClient``。'''

    def __init__(
        self,
        account: str,
        password: str,
        platform: int = DEFAULT_PLATFORM,
        channel: int = DEFAULT_CHANNEL,
        state_dir: Optional[str] = None,
        notify=None,
        qq_id: int = 0,
    ):
        self.account = account
        self.password = password
        # platform 是旧配置里的 SDK 平台号，pcr_client 不再使用；保留参数是为了
        # 不改 make_client 的调用方。真正决定游戏服的是 channel。
        self.platform = platform
        self.channel = channel
        self.state_dir = state_dir
        self.notifier = notify
        self.qq_id = qq_id
        self._client: Optional["BCRClient"] = None
        # 构造时就准备状态目录/设备指纹；旧实现也是 make_client 时就落盘。
        self._info = state.prepare(state_dir)

    @property
    def shouldLogin(self) -> bool:
        return self._client is None

    @property
    def viewer_id(self):
        return getattr(self._client, 'viewer_id', 0)

    def _storage_platform(self) -> int:
        '''config.json 的 channel 映射成账号库的服务器编号。

        旧客户端把 channel 原样塞进游戏 sdk_login；pcr_client 的服务器模型只有
        B服 / 渠道服两种，这里按 channel == 1（B 站官服）映射到 B服，其余映射
        到渠道服，并把 channel 继续透传给 sdk_login。
        '''
        return _B_ID if self.channel == 1 else _QU_ID

    async def login(self) -> "BCRClient":
        # 延迟 import：见模块头。
        from pcr_client import BCRClient, get_access_key

        info = self._info
        identity = info.get('identity') or {}
        uid, access_key = await get_access_key(
            self.account,
            self.password,
            self.qq_id,
            notifier=self.notifier,
            device=identity.get('sdk'),
        )

        client = BCRClient(
            uid,
            access_key,
            self._storage_platform(),
            channel=self.channel,
            version=info['game_version'],
        )
        for key in _DEVICE_HEADER_KEYS:
            if identity.get(key):
                client.headers[key] = identity[key]

        await client.login()
        # pcr_client 发现服务端版本更新时会改自己 headers 里的 APP-VER；
        # 写回本插件的 version.txt，下次启动不再拿旧版本去撞。
        new_version = client.headers.get('APP-VER')
        if new_version and new_version != info['game_version']:
            state.write_version(info['version'], new_version)
            info['game_version'] = new_version
        self._client = client
        return client

    async def get_profile(self, viewer_id: int) -> dict:
        '''登录（未登录时）并返回一份 /profile/get_profile 的字典。'''
        from pcr_client import NeedRefreshError

        if self._client is None:
            await self.login()
        try:
            response = await self._client.profile_get(int(viewer_id))
        except NeedRefreshError:
            # access_key 过期：用 config.json 里的帐密重新换一次，再查。
            await self.login()
            response = await self._client.profile_get(int(viewer_id))
        return response.dict()
