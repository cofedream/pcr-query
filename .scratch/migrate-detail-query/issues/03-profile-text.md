# 03: 文字版排版 `profile/`（含公主骑士 RANK）

**What to build:** `profile/text.py` 把 `/profile/get_profile` 的响应拼成一段文字，段落与文案逐字照搬 `pcrjjc2/create_text.py`（含【深域】与公主骑士 RANK）；`profile/rank.py` + `rank_exp.csv` 照搬 `rank_parse.py`。角色名解析与敏感词过滤做成可注入参数，模块本身不 import hoshino / nonebot（默认实现在函数体内延迟导入）。

**Blocked by:** None.

**Status:** ready-for-agent

- [ ] `generate_profile_text(data, name_of=None, filt=None)` 输出与旧实现逐字一致：昵称+等级 / 战力 / 公会 / 签名（空则整行省略）/ 看板角色（无则省略）/ 最后登录 / 区服 / 【冒险】三行 / 【竞技场】两行 / 【支援】六行 / 【深域】+ 公主骑士（都没有则两段一起省略）/ viewer_id（三位一组、组间两空格）
- [ ] `_quest_text` 兼容 `[区, 关, "30-1"]`、不足三元素、以及字符串
- [ ] 支援位按 `(friend,1..2)` + `(clan,1..4)` 取值，缺项显示「未设置」，`position` 非法或非 dict 元素跳过
- [ ] 角色名默认走 `from ...priconne import chara`（延迟导入，模块位于插件包下一层）；取不到名字时显示「未知角色」而不抛异常
- [ ] 默认过滤 = `zhconv.convert(..., 'zh-hans')` + `hoshino.util.filt_message`；注入时完全走注入值
- [ ] `query_knight_exp_rank` 与旧实现一致：按 mtime 缓存、二分、低于最低档取最小、超出上限取最大、非法输入按 0 处理
- [ ] `rank_exp.csv` 原样迁入（621 行，第 1 行为表头哈希）
- [ ] `profile/` 与 `game/` 一样不 import hoshino / nonebot

## Comments
