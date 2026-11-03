# -*- coding: utf-8 -*-
'''game.make_client 的接线测试：状态目录、版本默认值、请求头、凭据透传。

make_client 会 import pcrclient，而 pcrclient 要 msgpack / pycryptodome /
python-dateutil；仓库默认的跑法只带 pytest 与 requests，所以缺依赖时整份跳过。
这几条用例都不联网：make_client 只做本地准备，登录要等第一次 login()。
'''
import pytest

pytest.importorskip('msgpack')
pytest.importorskip('Crypto')
pytest.importorskip('dateutil')

import game  # noqa: E402  （先跳过再导入，缺依赖时不该炸收集）
from game.pcrclient import ApiException, pcrclient  # noqa: E402


def test_make_client_wires_state_dir_version_and_device(tmp_path):
    state_dir = tmp_path / 'pcr_query'

    client = game.make_client('13800000000', 'p@ss', state_dir=str(state_dir))

    assert isinstance(client, pcrclient)
    assert client.shouldLogin is True  # 构造时不登录，等第一次查询
    assert state_dir.is_dir()
    assert (state_dir / 'device.json').is_file()
    assert not (state_dir / 'version.txt').exists()
    assert client.headers['APP-VER'] == '11.7.2'
    assert client.headers['DEVICE-ID']
    assert client.headers['PLATFORM-OS-VERSION']


def test_make_client_reads_the_version_file_from_the_state_dir(tmp_path):
    state_dir = tmp_path / 'pcr_query'
    state_dir.mkdir()
    (state_dir / 'version.txt').write_text('12.0.1\n', encoding='utf-8')

    client = game.make_client('a', 'b', platform=3, channel=2,
                              state_dir=str(state_dir))

    assert client.headers['APP-VER'] == '12.0.1'
    assert (client.bsdk.platform, client.bsdk.channel) == (3, 2)


def test_make_client_passes_credentials_through(tmp_path):
    client = game.make_client(' 13800000000 ', 'p@ss',
                              state_dir=str(tmp_path / 'pcr_query'))

    assert client.bsdk.account == ' 13800000000 '
    assert client.bsdk.pwd == 'p@ss'


def test_api_exception_is_exposed_without_importing_pcrclient(tmp_path):
    assert game.ApiException is ApiException
