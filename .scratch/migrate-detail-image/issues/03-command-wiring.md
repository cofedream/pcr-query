# 03: 指令接上图片版——图 / 文字 / 默认模式

**What to build:** `详细查询图` 真的发图，`详细查询文字` 强制文字，不带后缀时按 `detail_query_mode` 走；图片生成失败给可读原因，Pillow 缺失不拖垮插件加载。

**Blocked by:** 01, 02

**Status:** resolved

- [x] 正则改为 `^详细查询(图|文字)? ?(\d{13})?$`
- [x] `详细查询图 <uid>` 同一条消息发资料卡 + 支援图（有深域再加深域图）
- [x] `详细查询文字 <uid>` 与 `详细查询 <uid>` 的文字分支一致
- [x] `profile/mode.py` 读 `config.json` 的 `detail_query_mode`，只认 `text` / `image`，非法 / 坏 JSON 回退 `text` 并 warning
- [x] 模式优先级：后缀 > 配置 > `text`
- [x] 图生成异常 → `查询出错，图片生成失败：…` + 堆栈进日志 + `at_sender`；深域图失败只 warning
- [x] Pillow / 图片模块 import 延迟：没装依赖时 `查公会` 与文字版照常，`详细查询图` 回可操作报错
- [x] 帮助文本补上图片版、`详细查询文字`；不包含头像框指令
- [x] `config.json.example` 补 `detail_query_mode`

## 验收

- 真机 `详细查询图 <uid>` 出 2–3 张图；`详细查询文字` 出文字；把配置改成 `image` 后 `详细查询` 出图。
- 在没装 Pillow 的环境里插件仍能加载，`详细查询图` 回提示。

## Comments

实现落地：

- 正则改为 `^详细查询(图|文字)? ?(\d{13})?$`；`详细查询图` 发 2–3 张 base64 图，
  `详细查询文字` 强制文字，不带后缀按 `detail_query_mode`。
- `profile/mode.py` 读配置，非法值 / 坏 JSON 回退 `text` 并 warning；帮助文本与
  `config.json.example` 同步。
- `profile.card` 与 `PIL` 都是 handler 内延迟 import；图片失败回可读文案，深域图
  失败只写日志。
- 用假 Hoshino 冒烟过三条分支：图（3 个 image segment）、文字、默认文字。

## Comments 2

2026-12-03：按用户要求去掉头像框指令。入口只保留 `详细查询` / `详细查询图` /
`详细查询文字`；`_frame_store`、`_send_frame_preview`、`change_frame`、`see_frame`
均已删除，`_finish_with_images` 不再按 QQ 取框。
