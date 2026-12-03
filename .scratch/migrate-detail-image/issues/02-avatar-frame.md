# 02: 头像框——选择、查看与持久化

**What to build:** 把旧插件的 `frame.json`、`查询头像框`、`更换头像框` 迁到状态目录与 `详细查询` 服务下；资料卡与支援图按查询人的 QQ 取框。坏文件、已被删掉的框、路径穿越都回退默认彩色。

**Blocked by:** 01

**Status:** wontfix

- [x] `profile/frames.py`：`FrameStore` 默认 `~/.hoshino/pcr_query/frame.json`，格式沿用 `default_frame` + `customize`
- [x] 文件缺失 / 坏 JSON / `customize` 非对象 → 默认 `color.png`，不建文件
- [x] `set(qq, frame)` 合并写入（不覆盖其他人的选择），未知框 / 路径穿越抛 `ValueError`
- [x] `list_frames()` 只列 `assets/frame/` 下真实存在的 `.png`
- [x] `更换头像框 <文件名>`（别名 `竞技场换头像框` / `更换竞技场头像框`）校验存在、写入、回预览图
- [x] `查询头像框`（别名 `查竞技场头像框` / `查询竞技场头像框`）回当前框预览
- [x] 两条指令挂在 `详细查询` 服务上，随服务开关一起启停
- [x] 资料卡 / 支援图按查询人 QQ 取框

## 验收

- `tmp_path` 下走一遍：默认 → 更换 → 再查 → 另一个 QQ 仍是默认；坏 JSON 不炸。
- 真机发一次 `更换头像框 gold.png`，再 `详细查询图` 看到金色框。

## Comments

实现落地：

- `profile/frames.py`：`FrameStore`（默认 `~/.hoshino/pcr_query/frame.json`）、
  `list_frames()` / `frame_path()`；写入用临时文件 + `os.replace`，并**合并**
  `customize`（修掉旧实现每换一次就把所有人选择覆盖成一个人的 bug）。
- 入口新增 `更换头像框`（含两个旧别名）与 `查询头像框`（含两个旧别名），都挂在
  `详细查询` 服务上；预览用 base64 发送，失败只写 warning。
- `tests/test_frames.py` 覆盖默认值、坏 JSON、合并写入、未知框 / 路径穿越。

## Comments

2026-12-03：按用户要求**去掉头像框相关指令**，本 ticket 不再实现。`查询头像框`
只能预览一张框素材，对查询没有别的用处；`更换头像框` 的按 QQ 存取也一并删除。

- 删除 `profile/frames.py` 与 `tests/test_frames.py`；
- 资料卡 / 支援图固定使用 `profile/assets/frame/color.png`，其余 9 个框素材删除；
- `frame.json` 不再读取，旧部署里的文件可以删除；
- 原先实现的代码已从当前分支移除，上面的勾选保留为当时的实现记录。
