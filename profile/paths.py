# -*- coding: utf-8 -*-
'''图片版用到的随包素材路径：模板 / 头像框 / 深域图标 / 字体。

只依赖标准库；素材缺失不在这里抛异常，由调用方决定降级方式。头像框固定用
`color.png`，不再提供按 QQ 更换的指令。
'''
import os

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(PACKAGE_DIR, 'assets')
FRAME_PATH = os.path.join(ASSETS_DIR, 'frame', 'color.png')
TALENT_DIR = os.path.join(ASSETS_DIR, 'talent_quest')
FONT_PATH = os.path.join(PACKAGE_DIR, 'fonts', 'SourceHanSansCN-Medium.otf')
