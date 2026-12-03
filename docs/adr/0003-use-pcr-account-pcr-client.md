# 改用 pcr-account 的 pcr_client，登录态不再由本插件独占

Status: accepted

[ADR-0002](0002-game-login-session-owned-by-plugin.md) 把整套游戏登录栈收进
`game/`，前提是当时没有一个生态级的共享登录层。现在这个前提被推翻了：作者把
kanna 的 `login.py` + `client/` 抽成了 [pcr-account](https://github.com/cofedream/pcr-account)，
其中 `pcr_client` 不依赖 hoshino / nonebot，提供 B 站 SDK 登录、渠道服 / 台服
客户端、版本自更新和 `/profile/get_profile` 的响应模型。

因此本插件改成 pcr-account 的消费者：

- 账号来源不变：仍是 `config.json` 的 `game` 段，单账号，不接 `pcr_account`
  的 per-QQ 账号库；
- 登录与协议改用 `pcr_client.get_access_key()` + `pcr_client.BCRClient`；
- 设备指纹仍由本插件的 `device.json` 管理，通过 `get_access_key(device=...)`
  传给 B 站 SDK 登录，并覆盖 `BCRClient` 的 `DEVICE-ID` / `DEVICE-NAME` /
  `GRAPHICS-DEVICE-NAME` / `PLATFORM-OS-VERSION`；
- 过码改用 pcr_client 的自动过码 + notifier 在线链接；本插件不再注册
  `/pcrval`，也不再自己实现打码队列；
- `platform` 配置保留兼容但不再使用；`channel == 1` 映射到 B服，其它映射到
  渠道服，并继续透传给游戏 `sdk_login`。

## Consequences

- pcr-query 多了一个运行时依赖：`pcr-account`（从 GitHub 安装）。测试环境要能
  import `pcr_client`；没装时登录相关用例跳过。
- 删除了 `game/pcrclient.py` / `bsgamesdk.py` / `rsacr.py` / `aiorequests.py` /
  `captcha.py`，协议与过码行为由 pcr-account 统一维护。
- 过码的等待时长、自动过码队列、在线链接文案改由 pcr-account 决定；本插件只
  注入私聊超管的 notifier。默认等待上限从 10 分钟变成 90 秒。
- `pcr_client` 目前只覆盖 B服 / 渠道服；台服仍是 `TWClient`，pcr-query 的
  单账号配置和 `bilibili官方服务器` 文案也只面向国服。
- 设备指纹没有丢：本插件仍是唯一生成和持久化 `device.json` 的地方，只是把
  它喂给 pcr_client。

## 什么情况下应该推翻它

- pcr_client 不再提供 `get_access_key(device=...)` 或 `BCRClient(channel=...)`，
  导致本插件无法保留独立设备指纹 / 渠道服参数；
- 需要 per-QQ 账号、共享登录会话或多账号：那时应该直接接入 `pcr_account`
  的 `AccountService` / `runtime`，而不是继续维护单账号配置；
- 官方提供无需登录的 `get_profile` 接口，整套登录栈都可以删掉。
