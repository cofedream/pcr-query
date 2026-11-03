# 01: 会战窗口日更

**What to build:** 定时刷新只在会战窗口（本月倒数第六天 ~ 次月 11 日）内每天 05:10 跑一次；窗口外一个请求都不发。窗口计算抽成不依赖 hoshino 的纯函数 `clan/window.py`，`config.json` 去掉 `hour` / `minute`。

**Blocked by:** 无（在 `migrate-clan-query` 合并后接上）

**Status:** resolved

- [x] `clan/window.py` 提供 `opens_on(year, month)` / `window_bounds(day)` / `in_battle_window(day)`，纯标准库、无 bot 依赖
- [x] 窗口 = 本月倒数第六天 ~ 次月 11 日，两端都含；11 日是为了收到 10 日 17:00 的结算快照
- [x] `__init__.py` 的 cron 固定 `hour=5, minute=10`，任务体先判窗口，窗口外只记一行跳过日志
- [x] `load_clan_config()` 只返回 `sessdata`；`_int_in_range` / `DEFAULT_HOUR` / `DEFAULT_MINUTE` 一并删掉
- [x] 窗口内仍走 `refresh_clan_index()`，幂等与互斥不变；开战当天空快照不改 meta
- [x] `tests/test_window.py` 覆盖：月末倒数第六天随月份天数浮动、闰年 2 月、窗口两端、跨年、月初结算尾巴、最后一份日快照必在窗口内、最晚结算快照必须收得到
- [x] README（配置 / 第一次使用 / 收录范围与新鲜度 / 会战期间的日更）、`config.json.example`、`GLOSSARY.md`（日快照 / 结算快照 / 会战期间）、ADR-0001 全部对齐
- [x] 离线冒烟：假 hoshino 加载插件 → cron 只注册一次且为 `hour=5, minute=10`；`config keys == ['sessdata']`；空窗期调用任务体不触发刷新；窗口内触发

## Comments

实现前的实测（41 届会战，只发只读请求）：每届恰好 5 份日快照、开战当天那份是空的、开战日在倒数第五~第十天之间浮动、结算快照在次月 5~10 日 17:00。据此定了「倒数第六天 ~ 次月 11 日」：起点不留余量（中间快照会被 prune 掉），终点多开一天（结算在 17:00、刷新在 05:10）。

修正记录：最初的方案是「~ 次月 10 日」，实现时发现 10 日 17:00 才落地的结算快照会被当天 05:10 的那一跑错过，因此窗口终点改为 11 日，并补了一条专门的单测。

验收：`pytest` 83 passed（原仓库 55 + 本次窗口单测 28）；离线冒烟通过的断言见上。当前线上库 meta 是 `202610射手座 / 2026-10-29 05:00 / 7480 行`，今天（2026-11-03）在窗口内，所以下一次 05:10 仍会跑一次幂等检查；202610 的结算快照预计 11-04 ~ 11-09 落地，落在窗口内，会被自动收进来。
