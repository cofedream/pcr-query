# -*- coding: utf-8 -*-
'''超管通知的纯逻辑：从超管列表里取出该发给谁。

这里不 import hoshino / nonebot：真正的私聊（挑 bot 账号、send_private_msg）
需要框架，写在插件入口里；本模块只回答「发给谁」，因此可以脱离 bot 单测。
'''


def first_superuser(superusers):
    '''取超管列表里的第一个 QQ；列表为空或缺失（None）时返回 None。'''
    for qq in superusers or ():
        return qq
    return None
