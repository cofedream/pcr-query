# -*- coding: utf-8 -*-
'''把渲染结果拼成要发出去的消息：首尾不留空行，图片之间也不插空行。

两个函数都只做字符串拼装，不 import hoshino / nonebot，入口与 pytest 都能直接用：

    text_message(body)        文字版：去掉正文首尾的换行；段落间的空行保留
    image_message(segments)   图片版：直接拼接 CQ 码，图片段之间不插文字换行

这里不负责生成 CQ 码，也不负责 ``\n`` 之外的空白（行尾空格、全角空格等）。
'''
from collections.abc import Iterable


def text_message(body: str) -> str:
    '''文字版消息：去掉正文首尾的空行，正文内部的分段空行保持原样。'''
    return body.strip('\r\n')


def image_message(segments: Iterable[str]) -> str:
    '''图片版消息：CQ 码之间不插换行。

    每张图是独立的 image 消息段，OneBot 会按段依次展示；在段之间塞 ``\n`` 只会
    多出一个文字空行。这里只做拼接，图片顺序由调用方决定。
    '''
    return ''.join(segments)
