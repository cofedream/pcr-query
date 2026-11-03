# -*- coding: utf-8 -*-
'''超管通知里唯一可单测的部分：发给谁。

真正的私聊发送（get_self_ids / send_private_msg）属于框架层，按 spec
不写自动化测试，交给 import 冒烟与真机验证。
'''
from clan.notify import first_superuser


def test_first_superuser_takes_the_first_qq():
    assert first_superuser([10001, 10002, 10003]) == 10001


def test_first_superuser_returns_none_when_list_is_empty():
    assert first_superuser([]) is None


def test_first_superuser_returns_none_when_config_is_missing():
    assert first_superuser(None) is None
