# -*- coding: utf-8 -*-
'''game.make_client / QueryClient 的接线测试。

登录协议在 pcr-account 的 pcr_client 里；这里只钉 pcr-query 自己的接线：
状态目录、设备指纹、channel → 服务器编号、access_key 过期后的重换。
所有用例都不联网：登录与 get_profile 都用 monkeypatch 替换掉。
'''
import asyncio
from types import SimpleNamespace

import pytest

import game


def _make(tmp_path, **kwargs):
    return game.make_client('13800000000', 'p@ss',
                            state_dir=str(tmp_path / 'pcr_query'), **kwargs)


def test_make_client_wires_state_dir_and_device(tmp_path):
    client = _make(tmp_path)

    assert isinstance(client, game.QueryClient)
    assert client.shouldLogin is True  # 构造时不登录，等第一次 get_profile()
    assert (tmp_path / 'pcr_query').is_dir()
    assert (tmp_path / 'pcr_query' / 'device.json').is_file()
    assert client._info['game_version'] == game.DEFAULT_VERSION
    assert client._info['identity']['DEVICE-ID']


def test_make_client_reads_the_version_file_from_the_state_dir(tmp_path):
    state_dir = tmp_path / 'pcr_query'
    state_dir.mkdir()
    (state_dir / 'version.txt').write_text('12.0.1\n', encoding='utf-8')

    client = _make(tmp_path)

    assert client._info['game_version'] == '12.0.1'


def test_make_client_passes_credentials_through(tmp_path):
    client = game.make_client(' 13800000000 ', 'p@ss',
                              state_dir=str(tmp_path / 'pcr_query'))

    assert client.account == ' 13800000000 '
    assert client.password == 'p@ss'


def test_channel_maps_to_storage_platform(tmp_path):
    assert _make(tmp_path, channel=1)._storage_platform() == 0   # B服
    assert _make(tmp_path, channel=2)._storage_platform() == 1   # 渠道服


def test_api_exception_is_exposed_without_importing_pcr_client():
    pcr_client = pytest.importorskip('pcr_client')
    assert game.ApiException is pcr_client.ApiException


def test_login_passes_device_and_credentials_to_pcr_client(tmp_path, monkeypatch):
    pcr_client = pytest.importorskip('pcr_client')
    calls = []

    async def fake_get_access_key(account, password, qq_id=0, notifier=None,
                                  device=None):
        calls.append({
            'account': account, 'password': password, 'qq_id': qq_id,
            'notifier': notifier, 'device': device,
        })
        return 'uid-1', 'access-key-1'

    class FakeBCRClient:
        def __init__(self, uid, access_key, platform, channel=1, version=None):
            self.uid = uid
            self.access_key = access_key
            self.platform = platform
            self.channel = channel
            self.version = version
            self.headers = {'APP-VER': version}
            self.login_calls = 0

        async def login(self):
            self.login_calls += 1

    monkeypatch.setattr(pcr_client, 'get_access_key', fake_get_access_key)
    monkeypatch.setattr(pcr_client, 'BCRClient', FakeBCRClient)
    monkeypatch.setattr(pcr_client, 'configure', lambda **kwargs: None)

    async def notifier(qq_id, message):
        pass

    client = _make(tmp_path, channel=1, notify=notifier)
    asyncio.run(client.login())

    assert calls[0]['account'] == '13800000000'
    assert calls[0]['password'] == 'p@ss'
    assert calls[0]['device'] == client._info['identity']['sdk']
    assert client._client.uid == 'uid-1'
    assert client._client.platform == 0
    assert client._client.channel == 1
    assert client._client.version == client._info['game_version']
    assert client._client.login_calls == 1
    # 持久化设备指纹覆盖 pcr_client 默认的 DEVICE-ID
    assert (client._client.headers['DEVICE-ID']
            == client._info['identity']['DEVICE-ID'])


def test_get_profile_returns_dict_and_refreshes_once(tmp_path, monkeypatch):
    pcr_client = pytest.importorskip('pcr_client')

    async def fake_get_access_key(*args, **kwargs):
        return 'uid-1', 'access-key-1'

    class FakeBCRClient:
        instances = []

        def __init__(self, *args, **kwargs):
            self.headers = {}
            self.profile_calls = []
            # 只让第一个客户端抛一次 NeedRefresh，验证 get_profile 会重换并重试。
            self.profile_error = (
                pcr_client.NeedRefreshError if not FakeBCRClient.instances else None
            )
            FakeBCRClient.instances.append(self)

        async def login(self):
            pass

        async def profile_get(self, viewer_id):
            self.profile_calls.append(viewer_id)
            if self.profile_error is not None:
                error, self.profile_error = self.profile_error, None
                raise error
            return SimpleNamespace(dict=lambda: {
                'user_info': {'user_name': '测试'},
            })

    monkeypatch.setattr(pcr_client, 'get_access_key', fake_get_access_key)
    monkeypatch.setattr(pcr_client, 'BCRClient', FakeBCRClient)
    monkeypatch.setattr(pcr_client, 'configure', lambda **kwargs: None)

    client = _make(tmp_path)
    data = asyncio.run(client.get_profile(1234567890123))

    assert data == {'user_info': {'user_name': '测试'}}
    assert len(FakeBCRClient.instances) == 2  # 第一次 NeedRefresh，重换后第二次
    assert FakeBCRClient.instances[0].profile_calls == [1234567890123]
    assert FakeBCRClient.instances[1].profile_calls == [1234567890123]
