# -*- coding: utf-8 -*-
'''「详细查询」的渲染：把 get_profile 的响应变成文本或账号详情图。

和 clan/ 一样，这个包**不得在模块顶层** import hoshino / nonebot；图片模块可以
在顶层 import PIL（入口延迟导入它，缺 Pillow 时只有图片版不可用）。pytest 拿
一份样本字典就能测。包内模块：

    text.py    完整账号详情排版（名字解析、名字过滤、用户文本过滤都可注入，
               默认实现延迟导入；角色名不过敏感词，见模块头）
    names.py   角色 id -> 国服官译名（数据在 chara_names.csv，由 tools 生成）
    message.py 文字/图片消息拼装：首尾不留空行，图片之间不插换行
    card.py    资料卡 / 支援图 / 深域图（头像用 avatars 注入，默认走星乃缓存；
               头像框固定 color.png）
    mode.py    detail_query_mode 配置读取
    paths.py   随包素材与字体路径
    rank.py    公主骑士经验 -> RANK 换算（数据在 rank_exp.csv）
'''
