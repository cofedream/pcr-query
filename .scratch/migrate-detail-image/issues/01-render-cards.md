# 01: 三张图能画出来——素材、字体与渲染核心

**What to build:** 把旧 `create_img.py` 的资料卡 / 支援图 / 深域图搬进 `profile/card.py`，素材与字体随包；头像加载做成可注入的 async 接缝，缺头像时画灰色占位。这一片结束时，给一份 fixture 与假头像就能在测试里生成三张尺寸正确的图。

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] `profile/assets/` 与 `profile/fonts/` 迁入模板、支援图、深域背景/图标、固定头像框 `color.png` 与 `SourceHanSansCN-Medium.otf`
- [x] `render_info_card` 输出 603×1097：昵称 / 等级 / 战力 / 公会 / 签名 / 看板角色 / 最后登录 / 区服 / 推图 / 双场 / 角色数 / 剧情 / 露娜塔 / viewer_id
- [x] `render_support_card` 输出 1902×830：好友 1–2、地下城 1–2、战队 1–2
- [x] `render_talent_card` 输出 1920×1080：五属性进度 + 公主骑士经验 / RANK；`talent_quest` 为空时返回 `None`
- [x] `generate_profile_images` async 编排：去重角色 id、并发加载头像、`asyncio.to_thread` 绘制、返回 2 或 3 张图
- [x] 头像缺失 / 加载异常 → 灰色「?」占位，不抛异常
- [x] 缺字段 / 支援位缺失 / `unit_data` 缺失 → 降级而不是抛异常
- [x] `viewer_id` 画全 13 位（修正旧实现只画前三组）
- [x] 推图 H / VH 画成一整段（修正旧实现把 `VH` 盖掉）
- [x] 只依赖标准库 + Pillow；不 import hoshino（默认头像加载器延迟 import）
- [x] `requirements.txt` 加 `Pillow`

## 验收

- 用 `tests/fixtures/profile.json` + 假头像渲染三张图，尺寸正确、非空白。
- 空 dict / `user_info` 缺失 / 支援列表缺失仍能出前两张图。

## Comments

实现落地：

- `profile/card.py` 三个同步渲染函数 + `generate_profile_images` async 编排；素材在
  `profile/assets/`（2.2 MB）、字体在 `profile/fonts/`（8.1 MB，含 OFL.txt）。
- 头像缺省走 `...priconne.chara` 的 async `get_icon()`，失败画灰色「?」；测试通过
  `avatars` / `load_avatar` 注入，不联网。
- 三处有意差异写进模块 docstring 与 README：viewer_id 画全 13 位、H/VH 一行、
  缺字段 / 缺头像降级。
- `requirements.txt` 加 `Pillow`；用 `uv run` 渲染三张 fixture 样张目检通过。
