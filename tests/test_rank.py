# -*- coding: utf-8 -*-
'''profile.rank 的行为测试：公主骑士累计经验 -> RANK。

期望值取自随模块迁入的 rank_exp.csv（第 1 级 0 经验，第 2 级 53235，
第 3 级 106470，末档 621 级 70969121），写成字面量是为了让这份测试在
csv 被换掉时**主动**失败，而不是跟着 csv 一起漂。

只 import 换算模块：不联网、不装 hoshino、不碰状态文件。
'''
from profile.rank import query_knight_exp_rank


def test_zero_exp_is_the_first_rank():
    assert query_knight_exp_rank(0) == 1


def test_exactly_at_a_rank_knot_returns_that_rank():
    assert query_knight_exp_rank(53235) == 2


def test_one_below_a_knot_is_still_the_previous_rank():
    assert query_knight_exp_rank(53234) == 1


def test_between_two_knots_returns_the_lower_rank():
    # 第 2 级 53235 ~ 第 3 级 106470 之间
    assert query_knight_exp_rank(80000) == 2


def test_exactly_at_the_last_knot_returns_the_last_rank():
    assert query_knight_exp_rank(70969121) == 621


def test_above_the_table_clamps_to_the_max_rank():
    assert query_knight_exp_rank(70969121 * 10) == 621


def test_negative_exp_clamps_to_the_min_rank():
    assert query_knight_exp_rank(-1) == 1


def test_none_exp_is_treated_as_zero():
    assert query_knight_exp_rank(None) == 1


def test_numeric_string_is_accepted():
    assert query_knight_exp_rank('53235') == 2


def test_garbage_is_treated_as_zero_instead_of_raising():
    assert query_knight_exp_rank('不是数字') == 1


def test_repeated_calls_agree():
    '''经验表有 mtime 缓存：第二次走缓存，结果不能和第一次不一样。'''
    table = (0, 53235, 70969121)

    assert [query_knight_exp_rank(exp) for exp in table] == [1, 2, 621]
    assert [query_knight_exp_rank(exp) for exp in table] == [1, 2, 621]
