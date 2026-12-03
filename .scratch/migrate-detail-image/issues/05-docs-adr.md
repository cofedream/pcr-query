# 05: 文档、ADR 与素材来源

**What to build:** README 不再说「图片版还没迁进来」：写清两条图片指令、`detail_query_mode`、固定头像框、头像缓存要求、Pillow 依赖、不再迁 `frame.json` 的说明与已知限制；素材/字体的来源与许可见 `assets`、`fonts` 下的说明；ADR 记录「进程内渲染 + 随包素材 + 借星乃头像缓存」这个决定。

**Blocked by:** 01, 02, 03

**Status:** resolved

- [x] README 用法 / 详细查询 / 配置 / 与 pcrjjc2 并存 / 已知限制 / 来源全部对齐
- [x] README 写清头像资源：星乃 `res/img/priconne/unit/` 缓存、占位图兜底、`tools/fetch_unit_icons.py`
- [x] README 写清不再迁 `frame.json`，图片固定 `color.png`
- [x] `GLOSSARY.md` 补「账号详情图」「资料卡」「支援图」「深域图」等词；「头像框」条目已删
- [x] `docs/adr/0004-*.md`：三个选项（外调图片服务 / 依赖 pcrjjc2 目录 / 随包渲染），取舍与推翻条件
- [x] `profile/assets/README.md`、`profile/fonts/README.md`：来源与许可
- [x] `requirements.txt` / `config.json.example` 与实现一致

## 验收

- README 里每条指令、路径、配置键都能 grep 到实现。
- 新部署按 README 步骤能出图；从 pcrjjc2 切换时不需要搬 `frame.json`。

## Comments

文档已落地：

- README：用法、详细查询、图片版、`detail_query_mode`、头像资源与
  `tools/fetch_unit_icons.py`、固定头像框、从 pcrjjc2 迁移（不再搬
  `frame.json`）、已知限制、许可与来源、开发测试全部对齐。
- `GLOSSARY.md` 新增账号详情图 / 资料卡 / 支援图 / 深域图；头像框条目在去掉指令时删除。
- `docs/adr/0004-image-rendering-in-process.md` 记录三个选项与推翻条件。
- `profile/assets/README.md`、`profile/fonts/README.md` + `OFL.txt` 记录素材与
  字体来源；`requirements.txt` / `config.json.example` 同步。
