# 01: 游戏登录栈迁入 `game/`（配置与状态解耦）

**What to build:** 把 `pcrclient.py`、`bsgamesdk.py`、`rsacr.py`、`device.py`、`aiorequests.py` 原样迁入 `game/` 子包，并把它与 `pcrjjc2` 的三处耦合就地解掉：账号密码从 `config.json` 的 `game` 段注入、`device.json` 与 `version.txt` 落 `~/.hoshino/pcr_query/`、超管通知换成 `SUPERUSERS`。迁完就能在脱离 bot 的脚本里登录并调 `/profile/get_profile`。

**Blocked by:** None.

**Status:** ready-for-agent

- [ ] `game/` 里的五个模块与 `pcrjjc2` 对应文件逐字一致，改动只限「配置来源 / 状态路径 / 通知回调 / 过码回调」四处
- [ ] `game/` 不 import hoshino / nonebot：账号、密码、状态目录、通知回调、过码回调都由构造参数注入
- [ ] `device.json` 首次启动生成在 `~/.hoshino/pcr_query/`（父目录自动创建），之后只读；仓库目录不被写入
- [ ] `version.txt` 缺失时用 `11.7.2`；服务器返回 `store_url` 时把新版本写回 `~/.hoshino/pcr_query/version.txt`，并让当次请求干净失败
- [ ] 账号在日志里只以掩码出现（`_mask`），密码、`access_key`、请求体一律不进日志
- [ ] `callapi` 保留 `timeout=10`、`IV` / `LEGACY_IV` 双解、`shouldLogin` 重登
- [ ] `aiorequests.py` 原样迁入，不重写成 `asyncio.to_thread`
- [ ] 用一句脚本（不启动 bot）能完成一次登录并拿到 `data_headers.viewer_id`
- [ ] 迁移前后的 `pcrclient` / `bsgamesdk` / `rsacr` 语义无差异（除上述四处）

## Comments
