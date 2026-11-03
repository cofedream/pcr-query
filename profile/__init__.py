# -*- coding: utf-8 -*-
'''「详细查询」的排版：把 get_profile 的响应变成能直接发到群里的文本。

和 clan/ 一样，这个包**不得** import hoshino / nonebot：排版是纯函数，
pytest 拿一份样本字典就能测。本 ticket 只有 text 一个模块，只出三行摘要；
ticket 03 会在同一层加上完整排版与公主骑士等级换算。
'''
