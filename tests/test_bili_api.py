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
