# 01: 插件骨架与公会总表存储基础

**What to build:** `pcr-query` 能作为 HoshinoBot 插件被加载，注册服务 `查公会`（bundle `pcr查询`），并在「什么都没准备」的世界里给出正确回应：`查公会` 无参数时讲用法，有参数而公会总表尚未建立时说明先请主人刷新，非超管或未配置 SESSDATA 时 `刷新公会总表` 被明确拒绝。同时落地公会总表的存储地基（建库、元信息、概要读取）与本仓的测试基线，使后续切片有可断言的基础。

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] 机器人启动后日志显示服务 `查公会` 注册成功，bundle 为 `pcr查询`，无 Service 重名断言；插件目录名带连字符时仍可被加载
- [x] `查公会` 不带参数 → 用法提示，含「查公会 事务所」「查公会 220」两个示例
- [x] 库为空或元信息缺失时 `查公会 关键词` → 提示公会总表还没建立、等主人跑一次刷新
- [x] 非超管触发 `刷新公会总表` → 提示只有主人才能刷新
- [x] 超管触发但配置里没有 SESSDATA → 提示去 config.json 的 clan_index.sessdata 填写，且不发任何外部请求
- [x] 配置缺失/损坏/字段非法（如 hour=25、minute="abc"、sessdata 非字符串）→ 回退为空 SESSDATA + 6:10，插件照常加载
- [x] 首次启动自动创建状态目录与数据库，重复启动幂等；仓库只提交留空的示例配置，真实配置被忽略
- [x] `clan.store` 不依赖 bot 框架，可脱离 Hoshino 单独 import；构造时可指定库路径
- [x] `latest_info()` / `total()` / `get_meta()` 在空库、缺元信息、元信息完整三种状态下返回约定值（不猜、不抛异常）
- [x] pytest 可运行，覆盖建库幂等、空库与缺元信息读取
- [x] 仓库带 AGPL-3.0 LICENSE（注明实现出自作者自己的 pcrjjc2 插件、与 cc004/pcrjjc2 原项目无关）与最小 README 骨架（功能一句话 + 用法三条）

## Comments

合并提交 `435349c`（`integrate/migrate-clan-query`）。验收：`pytest` 通过（骨架/配置回退/存储地基用例）；离线冒烟证明带连字符的包名可被 `nonebot.load_plugins` 加载、`Service(查公会, bundle=pcr查询)` 注册成功、首次启动自动建库到 `~/.hoshino/pcr_query/`；配置缺失/损坏/非法值全部回退为 6:10 + 空 SESSDATA 且日志行为符合 README。评审后追加 `8c6942d`（pytest 收集改用 `--confcutdir=tests` + `pythonpath = .`，从第二个 checkout 路径复跑验证）。全部切片合并后 `pytest` 55 passed；代码评审（Standards/Spec 双轴）发现的六项问题已在 `64058cd` 修正、`f0affea` 合入（移除第三接缝 `clan/notify.py`、README 配置告警措辞、测试 docstring/命名、空行、`_execute` 复用）。
