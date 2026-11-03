# -*- coding: utf-8 -*-
'''game.captcha 的行为测试：在线链接、/pcrval 解析、等码窗口、自动过码。

过码链在真机上要过 B 站风控和第三方打码队列，这里只测「不联网也该钉住」的部分：
链接怎么拼、回填指令怎么认、等码窗口什么时候算超时、自动过码最多试几轮。
时钟、sleep、打码队列、私聊回调全部注入假实现，所以零网络、零真实等待、
零 hoshino —— 「等 10 分钟」在 pytest 里是瞬时的。
'''
import asyncio
from urllib.parse import parse_qs, urlparse

import pytest

from game.captcha import (
    AutoSolver, CaptchaError, CaptchaTimeout, CaptchaUndeliverable,
    CaptchaVerifier, ValidateSlot, build_check_url, build_online_url,
    build_renew_url, build_request_message, parse_validate,
    queue_wait_seconds,
)

ONLINE = 'https://cc004.github.io/geetest/geetest.html'
QUEUE = 'https://pcrd.tencentbot.top'


def _run(coro):
    return asyncio.run(coro)


class FakeClock:
    '''假时钟：sleep 不真睡，只把时间往前推，并在推进时触发回调。

    on_sleep 用来模拟「等码期间超管恰好在第 N 秒把 validate 发了回来」。
    '''

    def __init__(self):
        self.now = 0.0
        self.sleeps = []
        self.on_sleep = None

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds
        if self.on_sleep is not None:
            self.on_sleep(self)


def _slot(clock, **kwargs):
    return ValidateSlot(clock=clock, sleep=clock.sleep, **kwargs)


class FakeQueue:
    '''假打码队列：按 url 给响应，顺便记下都请求了哪些地址。'''

    def __init__(self, renew, checks):
        self.renew = renew
        self.checks = list(checks)
        self.urls = []

    async def __call__(self, url):
        self.urls.append(url)
        if 'geetest_renew' in url:
            return self.renew
        return self.checks.pop(0)


class NoSolve:
    '''永远解不出来的自动过码：把流程推到「私聊超管」。'''

    async def solve(self, gt, challenge, gt_user_id):
        return None


class Solves:
    '''一上手就解出来的自动过码。'''

    def __init__(self, answer=('c-solved', 'g-solved', 'v-solved')):
        self.answer = answer

    async def solve(self, gt, challenge, gt_user_id):
        return self.answer


# ---------------------------------------------------------------------------
# 链接与文案
# ---------------------------------------------------------------------------

def test_online_url_carries_the_five_parameters():
    url = build_online_url('gt-1', 'ch-2', 'user-3')

    assert url.startswith(ONLINE + '?')
    assert parse_qs(urlparse(url).query) == {
        'captcha_type': ['1'],
        'challenge': ['ch-2'],
        'gt': ['gt-1'],
        'userid': ['user-3'],
        'gs': ['1'],
    }


def test_online_url_escapes_values_that_would_break_the_query():
    url = build_online_url('a&b', 'c?d', 'e f')
    query = parse_qs(urlparse(url).query)

    assert query['gt'] == ['a&b']
    assert query['challenge'] == ['c?d']
    assert query['userid'] == ['e f']
    assert ' ' not in url


def test_queue_urls_hit_the_auto_solve_service():
    assert build_renew_url('g', 'c', 'u').startswith(
        QUEUE + '/geetest_renew?captcha_type=1&')
    assert build_check_url('uuid-1') == QUEUE + '/check/uuid-1'


def test_queue_wait_is_capped_at_three_slots():
    assert queue_wait_seconds(0) == 0
    assert queue_wait_seconds(2) == 20
    assert queue_wait_seconds(5) == 30
    assert queue_wait_seconds('11') == 30
    assert queue_wait_seconds(-1) == 0
    assert queue_wait_seconds(None) == 0


def test_request_message_has_the_online_link_and_how_to_reply():
    message = build_request_message('gt-1', 'ch-2', 'user-3')

    assert build_online_url('gt-1', 'ch-2', 'user-3') in message
    assert 'challenge=ch-2' in message   # 链接被截断时手动拼接的那一段
    assert 'validate' in message
    assert '/pcrval' in message


# ---------------------------------------------------------------------------
# /pcrval 回填解析
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('text, expected', [
    ('/pcrval abcd1234', 'abcd1234'),
    ('pcrval abcd1234', 'abcd1234'),
    ('  /pcrval   abcd1234  ', 'abcd1234'),
    ('/PCRVAL abcd1234', 'abcd1234'),
])
def test_parse_validate_accepts_both_spellings(text, expected):
    assert parse_validate(text) == expected


@pytest.mark.parametrize('text', [
    '/pcrval', 'pcrval   ', '/pcrvalx abc', 'pcrval2 abc', '你好', '',
])
def test_parse_validate_ignores_everything_else(text):
    assert parse_validate(text) is None


# ---------------------------------------------------------------------------
# 等码窗口
# ---------------------------------------------------------------------------

def test_slot_is_quiet_until_the_verification_starts():
    slot = _slot(FakeClock())

    assert slot.waiting is False
    assert slot.offer('x') is False      # 没在等就回填：当没收到

    slot.begin()
    assert slot.waiting is True

    slot.end()
    assert slot.waiting is False


def test_superuser_fill_in_wakes_the_waiter_up():
    clock = FakeClock()
    slot = _slot(clock)
    slot.begin()
    clock.on_sleep = lambda c: slot.offer('9f8e7d') if c.now >= 2 else None

    assert _run(slot.wait()) == '9f8e7d'
    assert clock.now == 2                # 第 2 秒就醒，没空转到超时


def test_waiting_gives_up_after_the_timeout_and_clears_the_state():
    clock = FakeClock()
    slot = _slot(clock, timeout=30)
    slot.begin()

    with pytest.raises(CaptchaTimeout):
        _run(slot.wait())

    assert clock.now == 30
    assert slot.waiting is False
    assert slot.offer('too late') is False


def test_begin_reopens_a_fresh_window():
    clock = FakeClock()
    slot = _slot(clock, timeout=30)
    slot.begin()
    clock.now = 25                       # 自动过码已经花掉 25 秒
    slot.begin()                         # 换到人工过码：重新计时

    with pytest.raises(CaptchaTimeout):
        _run(slot.wait())

    assert clock.now == 25 + 30          # 自动过码花的 25 秒不占人工的额度


# ---------------------------------------------------------------------------
# 自动过码
# ---------------------------------------------------------------------------

def test_auto_solve_returns_the_validate_the_queue_produced():
    clock = FakeClock()
    queue = FakeQueue({'uuid': 'u1'}, [
        {'info': {'challenge': 'c9', 'gt_user_id': 'g9', 'validate': 'v9'}},
    ])
    solver = AutoSolver(fetch=queue, sleep=clock.sleep)

    assert _run(solver.solve('g', 'c', 'u')) == ('c9', 'g9', 'v9')
    assert queue.urls == [build_renew_url('g', 'c', 'u'),
                          build_check_url('u1')]


def test_auto_solve_waits_out_the_queue():
    clock = FakeClock()
    queue = FakeQueue({'uuid': 'u1'}, [
        {'queue_num': 5},
        {'queue_num': 0},
        {'info': {'challenge': 'c', 'gt_user_id': 'g', 'validate': 'v'}},
    ])
    solver = AutoSolver(fetch=queue, sleep=clock.sleep)

    assert _run(solver.solve('g', 'c', 'u')) == ('c', 'g', 'v')
    assert 30 in clock.sleeps            # min(5, 3) * 10


def test_auto_solve_gives_up_after_five_rounds():
    clock = FakeClock()
    queue = FakeQueue({'uuid': 'u1'}, [{'info': 'fail'}] * 5)
    solver = AutoSolver(fetch=queue, sleep=clock.sleep)

    assert _run(solver.solve('g', 'c', 'u')) is None
    assert len(queue.urls) == 10         # 每轮一次 renew + 一次 check


def test_auto_solve_treats_a_broken_queue_as_a_failed_round():
    clock = FakeClock()

    async def broken(url):
        raise RuntimeError('打码服务 502')

    solver = AutoSolver(fetch=broken, sleep=clock.sleep, rounds=2)

    assert _run(solver.solve('g', 'c', 'u')) is None


# ---------------------------------------------------------------------------
# 整条过码链
# ---------------------------------------------------------------------------

def test_verifier_uses_the_auto_solved_validate_without_bothering_superusers():
    slot = _slot(FakeClock())
    messages = []

    async def notify(text):
        messages.append(text)
        return 2

    verifier = CaptchaVerifier(notify, slot, solver=Solves())

    assert _run(verifier('g0', 'c0', 'u0')) == (
        'c-solved', 'g-solved', 'v-solved')
    assert messages == []
    assert slot.waiting is False


def test_verifier_messages_superusers_and_returns_what_they_fill_in():
    clock = FakeClock()
    slot = _slot(clock)
    messages = []

    async def notify(text):
        messages.append(text)
        return 2                         # 两个超管都收到了

    verifier = CaptchaVerifier(notify, slot, solver=NoSolve())
    clock.on_sleep = lambda c: slot.offer('9f8e7d') if c.now >= 3 else None

    assert _run(verifier('g0', 'c0', 'u0')) == ('c0', 'u0', '9f8e7d')
    assert len(messages) == 1
    assert build_online_url('g0', 'c0', 'u0') in messages[0]
    assert slot.waiting is False


def test_verifier_gives_up_at_once_when_nobody_can_be_messaged():
    clock = FakeClock()
    slot = _slot(clock)

    async def nobody(text):
        return 0                         # SUPERUSERS 为空，或者私聊全失败

    verifier = CaptchaVerifier(nobody, slot, solver=NoSolve())

    with pytest.raises(CaptchaUndeliverable):
        _run(verifier('g0', 'c0', 'u0'))

    assert clock.now == 0                # 一秒都不等
    assert slot.waiting is False


def test_verifier_gives_up_when_the_superuser_never_fills_in():
    clock = FakeClock()
    slot = _slot(clock, timeout=20)

    async def delivered(text):
        return 1

    verifier = CaptchaVerifier(delivered, slot, solver=NoSolve())

    with pytest.raises(CaptchaTimeout):
        _run(verifier('g0', 'c0', 'u0'))

    assert clock.now == 20
    assert slot.waiting is False


def test_verifier_logs_the_challenge_but_never_the_validate():
    clock = FakeClock()
    slot = _slot(clock)
    logs = []

    async def notify(text):
        return 1

    verifier = CaptchaVerifier(notify, slot, solver=NoSolve(), log=logs.append)
    clock.on_sleep = lambda c: slot.offer('secret-validate') if c.now >= 1 else None

    _run(verifier('gt-x', 'challenge-y', 'userid-z'))

    joined = '\n'.join(logs)
    assert 'gt-x' in joined
    assert 'challenge-y' in joined
    assert 'userid-z' in joined
    assert 'secret-validate' not in joined


def test_both_failure_modes_are_captcha_errors():
    assert issubclass(CaptchaTimeout, CaptchaError)
    assert issubclass(CaptchaUndeliverable, CaptchaError)
