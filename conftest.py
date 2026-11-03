# -*- coding: utf-8 -*-
'''pytest 配置：不要让 pytest 把仓库根目录当成 package。

根目录的 __init__.py 是 Hoshino 插件入口，pytest 8+ 收集 tests/ 时会把
父目录一并当 package 收集并在 setup 阶段 import 它——那需要 hoshino，
还会在 ~/.hoshino 下建库。这里把根目录按普通目录收集。

（在 pytest_configure 里注册为全局插件，才能作用于根目录这一层的
 hook proxy；根 conftest 自身的 hook 对那一层不可见。）
'''
from pathlib import Path

import pytest


class _RootAsPlainDirectory:
    def pytest_collect_directory(self, path, parent):
        if Path(path) == Path(parent.config.rootpath):
            return pytest.Dir.from_parent(parent, path=path)
        return None


def pytest_configure(config):
    config.pluginmanager.register(_RootAsPlainDirectory(), 'root_as_plain_dir')
