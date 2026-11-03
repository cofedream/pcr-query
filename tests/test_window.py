# -*- coding: utf-8 -*-
'''clan.window 的零网络单测：会战窗口的边界与跨月/跨年。'''
import datetime

import pytest

from clan import window


def d(text):
    return datetime.date.fromisoformat(text)


@pytest.mark.parametrize('year, month, expected', [
    (2026, 10, '2026-10-26'),  # 31 天的月份：31 - 5 = 26
    (2026, 9, '2026-09-25'),   # 30 天的月份：30 - 5 = 25
    (2026, 2, '2026-02-23'),   # 平年 2 月：28 - 5 = 23
    (2024, 2, '2024-02-24'),   # 闰年 2 月：29 - 5 = 24
    (2026, 12, '2026-12-26'),  # 年末，收工日要跨到次年 1 月
])
def test_opens_on_is_sixth_day_from_month_end(year, month, expected):
    '''开战日＝该月倒数第六天，随月份天数浮动。'''
    assert window.opens_on(year, month) == d(expected)


@pytest.mark.parametrize('day, expected', [
    # 起点：31 天的 10 月，26 日开窗
    ('2026-10-25', False),
    ('2026-10-26', True),
    # 尾巴：次月 11 日才收工（10 日 17:00 的结算快照，要等 11 日 05:10 那一跑才收到）
    ('2026-11-10', True),
    ('2026-11-11', True),
    ('2026-11-12', False),
    # 空窗期：12 日到下一个 25 日之间不刷新
    ('2026-11-24', False),
    ('2026-11-25', True),
    # 跨年
    ('2026-12-26', True),
    ('2027-01-11', True),
    ('2027-01-12', False),
    # 2 月（平年）开窗最早，是 23 日
    ('2026-02-22', False),
    ('2026-02-23', True),
    ('2026-03-10', True),
    ('2026-03-11', True),
    ('2026-03-12', False),
])
def test_in_battle_window_boundaries(day, expected):
    '''窗口两端都包含；窗口外必须为 False，否则非会战期还会发请求。'''
    assert window.in_battle_window(d(day)) is expected


@pytest.mark.parametrize('day, start, end', [
    # 会战期间的某天
    ('2026-10-27', '2026-10-26', '2026-11-11'),
    # 次月的结算尾巴，属于上一届的窗口
    ('2026-11-03', '2026-10-26', '2026-11-11'),
    ('2026-11-11', '2026-10-26', '2026-11-11'),
    # 空窗期里的某天，落点仍是下一个窗口
    ('2026-11-20', '2026-11-25', '2026-12-11'),
    # 跨年
    ('2027-01-03', '2026-12-26', '2027-01-11'),
])
def test_window_bounds_span_month_and_year(day, start, end):
    '''初一~初十属于上个月那届的尾巴，窗口要能跨月、跨年。'''
    assert window.window_bounds(d(day)) == (d(start), d(end))


def test_every_day_of_a_year_is_either_in_or_out_consistently():
    '''走一整年：in_battle_window 与 window_bounds 必须始终一致。'''
    day = d('2026-01-01')
    while day.year == 2026:
        start, end = window.window_bounds(day)
        assert (start <= day <= end) is window.in_battle_window(day)
        day += datetime.timedelta(days=1)


def test_latest_settlement_snapshot_is_still_inside_the_window():
    '''实测最晚的结算快照是次月 10 日 17:00（202509 双鱼座 10-10）。

    当天 05:10 那一跑早于它，所以窗口必须开到次月 11 日才收得到。
    '''
    assert window.in_battle_window(d('2025-10-11'))
    assert not window.in_battle_window(d('2025-10-12'))


def test_window_always_holds_the_last_daily_snapshot():
    '''会战最后一份日快照（开战日 + 4 天）必须落在窗口内。

    实测有届次比「倒数第六天」晚开（202606 巨蟹座 06-26 开、06-30 收尾），
    窗口若在倒数第二天就关，这份数据会被漏掉。
    '''
    for month in range(1, 13):
        start = window.opens_on(2026, month)
        for late_open in (0, 1):  # 惯例的那天，以及实测里晚一天开战的情况
            last_daily = start + datetime.timedelta(days=4 + late_open)
            assert window.in_battle_window(last_daily), (month, last_daily)
