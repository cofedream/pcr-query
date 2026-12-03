# -*- coding: utf-8 -*-
'''profile.message：发出去的消息首尾不留空行，图片段之间也不插空行。

文字版正文内部的段落空行是排版的一部分，不能一起 strip 掉；
图片版则依赖 QQ 自己把多个图片段换行，段间再塞 ``\n`` 会多出空行。
'''
from profile.message import image_message, text_message

IMAGE_A = '[CQ:image,file=base64://aaaa]'
IMAGE_B = '[CQ:image,file=base64://bbbb]'


def test_text_message_removes_blank_lines_at_both_ends():
    body = '\n\n昵称：布丁  Lv203\nviewer_id：1  234\n\n'

    assert text_message(body) == '昵称：布丁  Lv203\nviewer_id：1  234'


def test_text_message_keeps_intentional_paragraph_blank_lines():
    body = '昵称：布丁\n\n【冒险】\n主线：N 1-1'

    assert text_message(body) == body


def test_image_message_joins_image_segments_without_extra_newlines():
    message = image_message([IMAGE_A, IMAGE_B])

    assert message == IMAGE_A + IMAGE_B
    assert '\n' not in message


def test_image_message_has_no_blank_lines_at_either_end():
    message = image_message([IMAGE_A, IMAGE_B])

    assert message.startswith('[CQ:image')
    assert message.endswith(']')
