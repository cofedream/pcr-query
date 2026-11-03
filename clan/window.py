# -*- coding: utf-8 -*-
'''会战窗口：按日历回答「今天该不该刷新公会总表」。

只依赖标准库，**不要 import nonebot / hoshino**，要能脱离 bot 单独跑。

窗口的来历（2023-06 ~ 2026-10 共 41 届会战的实测结论，勿重复调研）：
- 官方在每月的倒数第六天开战、持续五天，每届恰好 5 份 **日快照**（05:00 一份），
  开战当天那份是空的（快照先于第一刀生成）。
- 会战结束后 6~11 天（次月 5~10 日）的 17:00，官方再补一份 **结算快照**，
  它才是最终成绩：202609 天蝎座第 1 名伤害 7120 亿 → 9013 亿，第 2/3 名互换。

于是窗口取「本月倒数第六天 ~ 次月 11 日」：

- 起点是惯例而不是铁律——实测 41 届里倒数第六天 23 届、第七天 10 届、第八天 6 届、
  第五天 1 届、第十天 1 届。早开晚开都不影响结果：公会总表只保留最新一份快照，
  抓早了的中间快照最终都会被打扫掉，只要窗口覆盖住最后一个日快照和结算快照。
- 终点留到次月 11 日，是为了不把结算快照漏在窗外：结算实测最晚在次月 10 日 17:00
  落地，而每日刷新在 05:10——当天那一跑比它早半天，所以窗口必须多开一天。
  否则表里永远只有「会战最后一天早上」的名次，而这份数据会在下一届开战时被清掉。
'''
import calendar
import datetime

# 开战日：月末倒数第六天（31 天的月份是 26 日，30 天是 25 日，2 月是 23/24 日）
_OPEN_BEFORE_MONTH_END = 5
# 收工日：次月的第几天。结算快照实测落在次月 5~10 日 17:00，而每日刷新在 05:10
# ——比它早半天，所以窗口必须开到 11 日，11 日那一跑才能收到 10 日 17:00 的结算。
_LAST_DAY_OF_NEXT_MONTH = 11


def _month_end(year, month):
    return datetime.date(year, month, calendar.monthrange(year, month)[1])


def _shift_month(year, month, delta):
    '''把 (year, month) 往前/后挪 delta 个月，自动跨年。'''
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def opens_on(year, month):
    '''某一届会战的开战日：该月倒数第六天。'''
    return _month_end(year, month) - datetime.timedelta(
        days=_OPEN_BEFORE_MONTH_END)


def window_bounds(day):
    '''day 所处的会战窗口，返回 (开战日, 收工日)，两端都含。

    day 在月初 11 日之前时，属于上一个月那届的尾巴。
    '''
    if day.day <= _LAST_DAY_OF_NEXT_MONTH:
        year, month = _shift_month(day.year, day.month, -1)
    else:
        year, month = day.year, day.month
    next_year, next_month = _shift_month(year, month, 1)
    return (opens_on(year, month),
            datetime.date(next_year, next_month, _LAST_DAY_OF_NEXT_MONTH))


def in_battle_window(day):
    '''day 是否落在会战窗口内；窗口外不该发任何请求。'''
    start, end = window_bounds(day)
    return start <= day <= end
