# -*- coding: utf-8 -*-
'''「详细查询」的排版：把 get_profile 的响应变成能直接发到群里的文本。

和 clan/ 一样，这个包**不得在模块顶层** import hoshino / nonebot：排版是纯函数，
pytest 拿一份样本字典就能测。包内两个模块：

    text.py  完整账号详情排版（名字解析与敏感词过滤可注入，默认实现延迟导入）
    rank.py  公主骑士经验 -> RANK 换算（数据在 rank_exp.csv）
'''
