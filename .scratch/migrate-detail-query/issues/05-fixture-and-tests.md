# 05: 契约 fixture、抓取脚本与排版测试

**What to build:** 一份 `tests/fixtures/profile.json`（按键是读者代码真实读到的字段、按读者要求的形状构造），一个 `tools/fetch_profile_fixture.py`（在能连游戏 API 的机器上跑一次，把真实响应覆盖同名文件），以及零网络、零 bot 的 pytest 用例。

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] `tests/fixtures/profile.json` 覆盖 `create_text.py` / `create_img.py` 读到的每一个字段：`user_info`（`user_name`/`team_level`/`total_power`/`user_comment`/`last_login_time`/`tower_cleared_floor_num`/`tower_cleared_ex_quest_count`/`unit_num`/`open_story_num`/`arena_group`/`arena_rank`/`arena_time`/`grand_arena_*`/`viewer_id`/`princess_knight_rank_total_exp`）、`clan_name`、`favorite_unit`、`quest_info`（`normal_quest`/`hard_quest`/`very_hard_quest`/`talent_quest`）、`friend_support_units`、`clan_support_units`
- [ ] `tools/fetch_profile_fixture.py`：读 `config.json` 的 `game` 段登录、调 `/profile/get_profile`、把 JSON 写进 `tests/fixtures/profile.json`；不含任何硬编码凭据
- [ ] `tests/test_profile_text.py`：完整 fixture 逐段断言；空 dict / `user_info` 缺失 / 字段为 `None` 不抛异常且降级 `?` / `未知`
- [ ] `tests/test_profile_text.py`：`_quest_text` 三种形状、支援位缺项与非法 `position`、深域 `clear_count` 的 0 / 1 / 10 / 11 / `None` / `"12"`、`name_of` 与 `filt` 注入生效
- [ ] `tests/test_rank.py`：0、档位中值、超上限、负数
- [ ] 测试只 import `profile.*` / `clan.*`，不 import 仓库根 `__init__.py`，不联网、不启动 bot、不写真实状态文件
- [ ] 仓库根目录 `python -m pytest` 全绿

## Comments
