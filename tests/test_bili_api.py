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


class TestBattleList:
    def test_returns_battle_list_payload(self, transport):
        battles = [{'id': '1093', 'name': '202610射手座'}]
        fake = transport(FakeResponse({'code': 0, 'data': battles}))

        assert bili_api.battle_list(SESSDATA_RAW) == battles
        assert fake.calls[0]['url'].startswith(
            bili_api.BASE + '/game/player/tools/pcr/clan_battle_list?')

    def test_missing_data_becomes_empty_list(self, transport):
        transport(FakeResponse({'code': 0}))

        assert bili_api.battle_list(SESSDATA_RAW) == []

    def test_api_error_propagates(self, transport):
        transport(FakeResponse({'code': -101, 'message': '未登录'}))

        with pytest.raises(bili_api.ClanApiError) as excinfo:
            bili_api.battle_list(SESSDATA_RAW)

        assert excinfo.value.code == -101


class TestRankingTimes:
    def test_battle_id_is_sent_as_string(self, transport):
        times = [{'ranking_time': 1762000000}]
        fake = transport(FakeResponse({'code': 0, 'data': times}))

        assert bili_api.ranking_times(SESSDATA_RAW, 1093) == times
        query = query_of(fake.calls[0]['url'])
        assert query['battle_id'] == '1093'

    def test_missing_data_becomes_empty_list(self, transport):
        transport(FakeResponse({'code': 0, 'data': None}))

        assert bili_api.ranking_times(SESSDATA_RAW, '1093') == []


class TestRankingPage:
    def test_returns_page_payload(self, transport):
        page = {
            'page': 1,
            'has_next_page': True,
            'ranking_list': [
                {'rank': 1, 'clan_name': '807事务所', 'leader_name': '会长',
                 'damage': 123456789},
            ],
        }
        fake = transport(FakeResponse({'code': 0, 'data': page}))

        got = bili_api.ranking_page(SESSDATA_RAW, 1093, '1762000000', 1)

        assert got == page
        query = query_of(fake.calls[0]['url'])
        assert query['battle_id'] == '1093'
        assert query['ranking_time'] == '1762000000'
        assert query['page'] == '1'

    def test_empty_page_returns_empty_ranking_list(self, transport):
        transport(FakeResponse(
            {'code': 0, 'data': {'page': 301, 'has_next_page': None,
                                 'ranking_list': []}}))

        got = bili_api.ranking_page(SESSDATA_RAW, '1093', '1762000000', 301)

        assert got['ranking_list'] == []
        assert got['has_next_page'] is None

    def test_missing_data_becomes_empty_dict(self, transport):
        transport(FakeResponse({'code': 0}))

        assert bili_api.ranking_page(SESSDATA_RAW, '1093', '1', 1) == {}


class TestOfficialSearchWrappers:
    def test_search_by_name_sends_name(self, transport):
        fake = transport(FakeResponse({'code': 0, 'data': []}))

        assert bili_api.search_clan_by_name(SESSDATA_RAW, '807事务所') == []
        query = query_of(fake.calls[0]['url'])
        assert query['name'] == '807事务所'
        assert '/game/player/tools/pcr/search_clan' in fake.calls[0]['url']

    def test_search_by_rank_sends_int_rank(self, transport):
        fake = transport(FakeResponse({'code': 0, 'data': []}))

        assert bili_api.search_clan_by_rank(SESSDATA_RAW, '220') == []
        assert query_of(fake.calls[0]['url'])['rank'] == '220'


class TestDependencyBoundary:
    def test_module_imports_only_requests_and_stdlib(self):
        '''模块要能脱离 bot 单独跑：不得 import hoshino / nonebot / 相对模块。'''
        import ast
        import pathlib

        source = pathlib.Path(bili_api.__file__).read_text(encoding='utf-8')
        roots = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, '不允许相对 import'
                assert node.module, '不允许无模块名的 import'
                roots.add(node.module.split('.')[0])

        assert roots <= {'hashlib', 'time', 'urllib', 'uuid', 'requests'}
