# -*- coding: utf-8 -*-
'''clan.bili_api 的零网络单测：签名规则、Cookie 编码、错误码语义。'''
import hashlib

import pytest

from clan import bili_api

# 工具箱前端的固定协议常量（照抄自前端请求，不是从被测模块读的）
APPKEY_LITERAL = 'f07288b7ef7645c7a3997baf3d208b62'
SECRET_LITERAL = 'mNnGiylYAFXbY0gPy4Zw2nG+dz1t6TYHENz61fxR3Ic='
NONCE_LITERAL = '0123456789abcdef0123456789abcdef'
TS_LITERAL = 1700000000000  # time.time() == 1700000000.0 时的毫秒时间戳


@pytest.fixture
def frozen(monkeypatch):
    '''冻结时间与随机源，让 sign() 可复现。只替换模块内的引用。'''

    class _Time:
        @staticmethod
        def time():
            return TS_LITERAL / 1000.0

    class _Uuid:
        @staticmethod
        def uuid4():
            class _U:
                hex = NONCE_LITERAL

            return _U()

    monkeypatch.setattr(bili_api, 'time', _Time)
    monkeypatch.setattr(bili_api, 'uuid', _Uuid)


def md5_hex(text):
    return hashlib.md5(text.encode()).hexdigest()


class TestSign:
    def test_keys_are_sorted_and_empty_values_dropped(self, frozen):
        # 手写期望的原始串：键升序、值原样、空值不参与
        raw = ('a=1&appkey=' + APPKEY_LITERAL + '&b=2&nonce=' + NONCE_LITERAL
               + '&ts=' + str(TS_LITERAL))
        expected = md5_hex(raw + '&secret=' + SECRET_LITERAL)

        got = bili_api.sign({'b': '2', 'a': '1', 'empty': '', 'none': None})

        assert got['sign'] == expected
        assert 'empty' not in got and 'none' not in got
        assert got['appkey'] == APPKEY_LITERAL
        assert got['nonce'] == NONCE_LITERAL
        assert got['ts'] == TS_LITERAL
        assert isinstance(got['ts'], int)

    def test_values_are_not_url_encoded_before_signing(self, frozen):
        # 值里的空格与 & 原样进入签名串，不编码
        raw = ('appkey=' + APPKEY_LITERAL + '&nonce=' + NONCE_LITERAL
               + '&q=a b&c&ts=' + str(TS_LITERAL))
        expected = md5_hex(raw + '&secret=' + SECRET_LITERAL)

        got = bili_api.sign({'q': 'a b&c'})

        assert got['sign'] == expected

    def test_does_not_mutate_input(self, frozen):
        params = {'a': '1'}
        bili_api.sign(params)
        assert params == {'a': '1'}


# --- 传输层替身：不联网，只记录被发出的请求、按剧本返回 -----------------
SESSDATA_RAW = 'ab%2Ccd*ef,gh'  # 原值里带 , 和 *，服务端要求 Cookie 里是编码形式
SESSDATA_QUOTED = 'ab%252Ccd%2Aef%2Cgh'


class FakeResponse:
    def __init__(self, body=None, json_error=None, http_error=None):
        self._body = body
        self._json_error = json_error
        self._http_error = http_error

    def raise_for_status(self):
        if self._http_error is not None:
            raise self._http_error

    def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._body


class FakeTransport:
    '''替换 bili_api.requests.get，记录每次调用的 url / headers / timeout。'''

    def __init__(self, response):
        self.response = response
        self.calls = []

    def __call__(self, url, headers=None, timeout=None):
        self.calls.append({'url': url, 'headers': headers, 'timeout': timeout})
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


@pytest.fixture
def transport(monkeypatch):
    def install(response):
        fake = FakeTransport(response)
        monkeypatch.setattr(bili_api.requests, 'get', fake)
        return fake

    return install


def query_of(url):
    from urllib.parse import parse_qs, urlsplit

    assert urlsplit(url).query, '请求 URL 里必须有签名后的查询串'
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


class TestGet:
    def test_sessdata_goes_url_encoded_into_cookie_header_only(self, transport):
        import urllib.parse

        fake = transport(FakeResponse({'code': 0, 'data': {'ok': True}}))

        body = bili_api.get('/some/path', SESSDATA_RAW, foo='bar')

        assert body == {'code': 0, 'data': {'ok': True}}
        call = fake.calls[0]
        assert call['headers']['Cookie'] == (
            'SESSDATA=' + urllib.parse.quote(SESSDATA_RAW, safe=''))
        assert call['headers']['Cookie'] == 'SESSDATA=' + SESSDATA_QUOTED
        assert SESSDATA_RAW not in call['url']
        assert SESSDATA_QUOTED not in call['url']
        assert call['timeout'] == 15

    def test_request_headers_and_signature_params(self, transport):
        fake = transport(FakeResponse({'code': 0, 'data': []}))

        bili_api.get('/some/path', SESSDATA_RAW, foo='bar')

        call = fake.calls[0]
        assert call['url'].startswith(bili_api.BASE + '/some/path?')
        headers = call['headers']
        assert headers['User-Agent'] == bili_api.UA
        assert headers['Referer'] == 'https://game.bilibili.com/tool/pcr/'
        assert headers['Origin'] == 'https://game.bilibili.com'
        assert 'json' in headers['Accept']
        query = query_of(call['url'])
        assert query['foo'] == 'bar'
        for key in ('ts', 'nonce', 'appkey', 'sign'):
            assert key in query
        assert query['appkey'] == APPKEY_LITERAL
        assert len(query['sign']) == 32

    def test_empty_values_are_not_sent(self, transport):
        fake = transport(FakeResponse({'code': 0, 'data': []}))

        bili_api.get('/some/path', SESSDATA_RAW, keep='1', drop='', null=None)

        query = query_of(fake.calls[0]['url'])
        assert query['keep'] == '1'
        assert 'drop' not in query and 'null' not in query

    def test_network_error_becomes_code_minus_one_without_sessdata(
            self, transport):
        import requests

        transport(requests.ConnectionError('boom'))

        with pytest.raises(bili_api.ClanApiError) as excinfo:
            bili_api.get('/some/path', SESSDATA_RAW)

        err = excinfo.value
        assert err.code == -1
        assert 'ConnectionError' in err.message
        assert SESSDATA_RAW not in str(err)
        assert SESSDATA_QUOTED not in str(err)

    def test_http_error_becomes_code_minus_one(self, transport):
        import requests

        transport(FakeResponse(http_error=requests.HTTPError('500')))

        with pytest.raises(bili_api.ClanApiError) as excinfo:
            bili_api.get('/some/path', SESSDATA_RAW)

        assert excinfo.value.code == -1

    def test_non_json_body_becomes_code_minus_one(self, transport):
        transport(FakeResponse(json_error=ValueError('not json')))

        with pytest.raises(bili_api.ClanApiError) as excinfo:
            bili_api.get('/some/path', SESSDATA_RAW)

        assert excinfo.value.code == -1

    def test_non_dict_body_becomes_code_minus_one(self, transport):
        transport(FakeResponse(['not', 'a', 'dict']))

        with pytest.raises(bili_api.ClanApiError) as excinfo:
            bili_api.get('/some/path', SESSDATA_RAW)

        assert excinfo.value.code == -1

    def test_business_code_and_message_are_passed_through(self, transport):
        transport(FakeResponse({'code': 12345, 'message': '参数错误'}))

        with pytest.raises(bili_api.ClanApiError) as excinfo:
            bili_api.get('/some/path', SESSDATA_RAW)

        assert excinfo.value.code == 12345
        assert excinfo.value.message == '参数错误'

    def test_expired_sessdata_code_is_preserved(self, transport):
        transport(FakeResponse({'code': -101, 'message': '未登录'}))

        with pytest.raises(bili_api.ClanApiError) as excinfo:
            bili_api.get('/some/path', SESSDATA_RAW)

        assert excinfo.value.code == -101
        assert SESSDATA_RAW not in str(excinfo.value)
