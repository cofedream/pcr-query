# -*- coding: utf-8 -*-
'''运行时状态：设备指纹与游戏版本，全部落在 ~/.hoshino/pcr_query/ 下。

为什么要搬出插件目录：插件目录就是 git 工作区，升级靠 git pull —— 在里面写
device.json / version.txt 既会把工作区弄脏，升级时也会丢。设备指纹更是不能丢：
换掉指纹等于换一台新手机，反而更容易撞风控（见 device.py 的说明）。

只依赖标准库与同包的 device，**不 import hoshino / nonebot**：这个模块要能
被 pytest 直接跑，用 tmp_path 当状态目录，绝不碰真实的家目录。
'''
import os
from os.path import abspath, dirname, expanduser, join

from . import device

DEFAULT_STATE_DIR = expanduser('~/.hoshino/pcr_query')

# 仓库里带的版本号文件：它是随包发布的**种子**版本号，不是运行时状态（运行时状态
# 全在状态目录 ~/.hoshino/pcr_query/ 下，见 DEFAULT_STATE_DIR）。它是「内置默认版本」
# 的来源，缺了这个文件才用下面的常量（版本号被服务端判定过期后，新版本会写进状态
# 目录里的那份，不动仓库里这份）。
_BUNDLED_VERSION_FILE = join(dirname(abspath(__file__)), 'version.txt')
FALLBACK_VERSION = '11.7.2'


def _bundled_version() -> str:
    try:
        with open(_BUNDLED_VERSION_FILE, encoding='utf-8') as fp:
            return fp.read().strip() or FALLBACK_VERSION
    except OSError:
        return FALLBACK_VERSION


DEFAULT_VERSION = _bundled_version()


def paths(state_dir=None) -> dict:
    '''运行时状态文件的路径；只看路径，不建目录、不读文件。'''
    root = abspath(expanduser(state_dir or DEFAULT_STATE_DIR))
    return {
        'dir': root,
        'device': join(root, 'device.json'),
        'version': join(root, 'version.txt'),
    }


def read_version(path) -> str:
    '''读版本文件；缺失、读不出来、空文件都回落到内置默认版本。'''
    try:
        with open(path, encoding='utf-8') as fp:
            return fp.read().strip() or DEFAULT_VERSION
    except OSError:
        return DEFAULT_VERSION


def write_version(path, version) -> None:
    '''把服务器提示的新版本写回版本文件（目录由 prepare() 保证已存在）。'''
    with open(path, 'w', encoding='utf-8') as fp:
        print(version, file=fp)


def prepare(state_dir=None) -> dict:
    '''建好状态目录、加载或生成设备指纹、读出游戏版本，一次备齐。

    返回 {'dir', 'device', 'version', 'game_version', 'identity'}。
    幂等：目录已在、设备指纹与版本文件都已存在时只读不写。
    '''
    info = paths(state_dir)
    os.makedirs(info['dir'], exist_ok=True)
    info['identity'] = device.configure(info['dir'])
    info['game_version'] = read_version(info['version'])
    return info
