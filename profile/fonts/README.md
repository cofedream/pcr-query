# 字体来源

`SourceHanSansCN-Medium.otf`：思源黑体（Source Han Sans）简体中文 Medium，
`profile/card.py` 用它画资料卡 / 支援图 / 深域图上的所有文字。

- 项目：<https://github.com/adobe-fonts/source-han-sans>
- 许可：SIL Open Font License 1.1，全文见同目录 `OFL.txt`
- 随包分发时保留 `OFL.txt`，不要单独售卖字体文件

旧实现里的 `pcrcnfont.ttf` / `pcrtwfont.ttf` 在 `create_img.py` 里已经被注释掉
（字体有问题），本仓库不迁；只保留实际用到的这一份。

换字体会改变所有文字的宽度与右对齐位置（`profile/card.py` 里全是绝对坐标），
换完必须重新目检三张图，并跑一遍 `tests/test_card.py`。
