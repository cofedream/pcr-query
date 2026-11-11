# 迁移「详细查询」到 pcr-query

Status: ready-for-agent
Type: spec
Branch: feat/migrate-detail-query

## Problem Statement

「详细查询」现在住在 `pcrjjc2` 插件里，和竞技场推送、竞技场历史、绑定、会战监控、账号登录搅在同一个包内：

- 只想查「某个账号练成什么样」的部署，得整套装 `pcrjjc2`——连 `account.json`（**明文账号密码**）、`binds.json`、`device.json` 设备指纹、风控过码、竞技场推送、会战监控一起进来。
- 它和「竞技场推送」共用 `Service('竞技场推送')` 与一份 `binds.json`：两边改动互相牵连，群管理的开关粒度也只能是「全部竞技场功能」。
- `pcr-query` 已经建立（含 `GLOSSARY.md`、ADR-0001、issue tracker 约定与「查公会」），但它目前只有查公会一项；账号详情是它要承载的第二项查询，而**它的数据只能从游戏接口拿**，本仓库还没有任何游戏登录能力。

## Solution

把「详细查询」迁到 `pcr-query` 作为一个**独立的 Hoshino 服务**，**第一批只落文字版**：

- 新 `Service('详细查询', bundle='pcr查询')`，指令 `^详细查询(图)? ?(\d{13})?$`，只查账号详情，**不迁绑定**——一律显式带 uid。
- 迁入**整套游戏登录栈**：`pcrclient` + `bsgamesdk` + `rsacr` + 设备指纹 + 二次验证过码，落在 `game/` 子包；凭据进 `config.json` 的 `game` 段，运行时状态（设备指纹、游戏版本）落 `~/.hoshino/pcr_query/`。
- 过码 = **自动过码**（`pcrd.tencentbot.top`）+ **在线链接人工兜底**（`cc004.github.io/geetest/geetest.html`）+ `/pcrval` 回填。**不迁**本地 `/geetest` 页面（Quart blueprint / jinja2 / `public_address` 一概不要）。
- 文字排版逐字照搬现状（含【深域】与公主骑士 RANK）；角色名解析与敏感词过滤做成**可注入参数**，让 pytest 不装 hoshino 也能测。
- 图片版（真图、深域图、头像框）整批留给第二个 spec；本批 `详细查询图` 先回一句降级说明，然后照常出文字版。

## User Stories

**安装与身份**

1. 作为只想查账号详情的服主，我希望单独放 `pcr-query` 就能用，不必安装 `pcrjjc2`（不需要竞技场推送、历史、绑定、会战监控）。
2. 作为已经在跑 `pcrjjc2` 的服主，我希望把它的「详细查询」注册摘掉之后，群里的输出与我熟悉的一模一样（指令、段落顺序、文案、失败兜底），这样迁移对群友是无感的。
3. 作为服主，我希望凭据只在我自己的 `config.json` 里（已进 `.gitignore`），仓库里只有一份留空的示例，这样密码不会跟着 git 走。
4. 作为服主，我希望设备指纹与游戏版本号存在 `~/.hoshino/pcr_query/` 而不是插件目录，这样升级插件不会丢数据、也不会把 git 工作区弄脏。
5. 作为群管理员，我希望用 `启用 详细查询` / `禁用 详细查询` 逐群开关，这样某些群可以不给查账号。

**查询**

6. 作为群友，我希望 `详细查询 1234567890123` 直接得到一份文字版账号详情：昵称 / 等级 / 战力 / 公会 / 签名 / 看板角色 / 最后登录 / 区服 / 【冒险】/【竞技场】/【支援】/【深域】/公主骑士 / viewer_id。
7. 作为群友，我希望不带 uid 时看到用法示例，而不是没有响应。
8. 作为群友，我希望查**别人**的 uid 也能出结果（不需要是我自己），因为这本来就是看别人练度的功能。
9. 作为群友，我希望 `详细查询图 1234567890123` 先收到一句「图片版还没迁进来，先给你文字版」，然后仍能拿到文字版，而不是石沉大海。
10. 作为群友，我希望排版里的角色名用游戏内简中名字，昵称与签名过敏感词过滤，这样不会把敏感词贴到群里。
11. 作为群友，我希望数据里缺字段时看到 `?` / `未知` 而不是报错，这样接口加字段、减字段不会让查询挂掉。

**登录与风控**

12. 作为服主，我不需要任何「登录」指令：第一次有人查询时插件自己登录。
13. 作为服主，账号密码没填时，群里直接回「去 config.json 的 game 段填 account 与 password」，不发请求。
14. 作为服主，被二次验证时插件先自动过码；自动过码失败会私聊超管一个**在线**验证链接（不需要公网 IP，也不需要 bot 开网页）。
15. 作为超管，我解完验证码用 `/pcrval xxxx`（或 `pcrval xxxx`）回填即可，`SUPERUSERS` 里任何一个人都能做。
16. 作为群友，在等验证码期间我收到「账号正在等验证码，请稍后再试」，而不是几十秒无响应。
17. 作为服主，游戏版本过期（`APP-VER`）时插件自己把新版本写进 `~/.hoshino/pcr_query/version.txt`，这一次查询干净失败、下一次自动跟上。
18. 作为运维，我希望日志里账号只以掩码出现、密码永不落日志，这样贴日志求助不会泄露凭据。
19. 作为服主，我希望等验证码最多等 10 分钟就自动放弃（并把失败说清楚），而不是把整个查询功能永久钉死。

**配置**

20. 作为服主，我只想填 `account` 与 `password` 两项，`platform` / `channel` 省略也能跑（默认 2 / 1）。
21. 作为服主，`config.json` 缺失、不是合法 JSON、`game` 不是对象、字段类型不对——都回退成「未配置」并留一条 warning，绝不阻断插件加载。

## Implementation Decisions

### 服务与指令

- 注册服务 `详细查询`（bundle `pcr查询`），帮助文本两行：
  ```
  [详细查询 <uid>] 查询账号详细状态（文字版，含深域 / 公主骑士）
  [pcrval <validate>] 超管：回填二次验证结果
  ```
- 正则 `^详细查询(图)? ?(\d{13})?$`（照旧接受一个可选空格）。`详细查询文字` **不再匹配**（本批没有图片模式可切）。
- 不带 uid → `用法：详细查询 <13位uid>\n例如：详细查询 1234567890123`。
- 非 13 位输入（`详细查询 123`、`详细查询 abc`）正则不匹配 ⇒ **静默无响应**，与旧实现一致。要让它有回应得放宽正则，属于本 spec 之外的行为变更。
- `详细查询图 <uid>`：先发一句 `（图片版还没迁进来，先给你文字版）`，再把文字版附在后面，**同一条消息**。
- 回填指令同时接受 `/pcrval xxxx` 与 `pcrval xxxx` 两种写法；发送者不在超管列表（`SUPERUSERS`）里则**静默忽略**，不在群里暴露凭据流程。
- 查询成功不 @ 查询人，出错才 `at_sender=True`（沿用旧行为）。

### 取数

- 全局锁（`asyncio.Lock`）串行化「登录 + 请求」：未登录则先登录，再调 `/profile/get_profile`，参数 `target_viewer_id` 取 uid 的整数形式。
- 等码标志 `validating` 为真时，新查询立即抛「账号正在等验证码，请稍后再试」，不去排队等锁。
- `ApiException` → `查询出错，{e}`；其他异常 → `查询出错，{类型名} {e}`，堆栈进日志。

### 登录栈（`game`）

- 原样迁入旧实现的五个模块——游戏客户端、B 站 SDK 登录、RSA 加密、设备指纹、异步 HTTP 包装——统一收进 `game` 子包（不依赖 bot 框架），**只允许四类改动**：
  1. 配置来源：`account.json` → `config.json` 的 `game` 段；
  2. 状态路径：`device.json` / `version.txt` → `~/.hoshino/pcr_query/`（目录自动创建）；
  3. 通知：`sendToAdmin`（读 `account.json` 的 `admin`）→ 私聊 `SUPERUSERS`；`errlogger` 同；
  4. 过码链：见下节。
- `game` **不 import hoshino / nonebot**：账号密码、状态目录、通知回调、过码回调全部由入口构造时注入。
- 保留全部既有行为：账号掩码 `_mask`、密码不落日志、请求 `timeout=10`、`APP-VER` 自更新（`store_url` → 版本号 → 写文件 → 本次抛错、下次生效）、`IV` 与 `LEGACY_IV` 双解、`shouldLogin` 重登。
- 异步 HTTP 包装（`requests` + `run_in_executor`）原样迁入，不重写成 `to_thread`：游戏客户端全是 async 调用链，重写只会扩大差异面。
- 版本默认 `11.7.2`（`version.txt` 缺失时）。

### 过码链

1. `login1` 返回 `200000`（二次验证）→ `captch()` 取 `gt` / `challenge` / `gt_user_id`。
2. **自动过码**：`https://pcrd.tencentbot.top/geetest_renew?captcha_type=1&challenge=…&gt=…&userid=…&gs=1` → 轮询 `https://pcrd.tencentbot.top/check/{uuid}`，最多 5 轮；返回 `queue_num` 时按 `min(queue_num, 3) * 10` 秒等待（沿用旧值）。
3. 自动过码失败或异常 → 私聊**所有** `SUPERUSERS`（不再像旧实现只发给一个 `admin`；谁在线谁处理）：
   ```
   pcr 游戏账号登录需要验证码，请打开下面链接完成验证：
   https://cc004.github.io/geetest/geetest.html?captcha_type=1&challenge=…&gt=…&userid=…&gs=1
   解完后把第一行 validate= 后面的内容，用 /pcrval <内容> 发给我。
   ```
4. 等 `/pcrval` 回填，**最多等 10 分钟**；超时则放弃、清掉 `validating`、把「等验证码超时」当登录失败抛给当次查询。旧实现无限等，会把查询功能永久钉死，这一处是**有意的行为改良**。
5. 自动过码成功则直接 `login2`。

### 文字排版（`profile`）

- `profile.text.generate_profile_text(data, name_of=None, filt=None)`。
  - 默认 `name_of` 在**函数体内**延迟 `from ...priconne import chara`（`...` = 插件包上一层 = `hoshino.modules`，因此本模块必须位于插件包下一层）；
  - 默认 `filt` = `zhconv.convert(str(v), 'zh-hans')` + `hoshino.util.filt_message`。
  - 两者都可注入，测试传桩，pytest 因此不需要 hoshino。
- 段落顺序、文案、各常量表、数字分组、推图进度的形状兼容、区服名，全部逐字照搬旧实现的排版模块。
- `profile.rank`：照搬旧实现的公主骑士经验换算（按文件 mtime 缓存、二分、越界取端点），带同一份 `rank_exp.csv` 数据文件。
- `profile` 同样不 import hoshino / nonebot。

### 配置

- `config.json` 形状：
  ```json
  {
    "clan_index": { "sessdata": "…" },
    "game": { "account": "", "password": "", "platform": 2, "channel": 1 }
  }
  ```
- `account` / `password` 必填（空串视为未配置）；`platform` / `channel` 可省略，非整数回退 2 / 1。
- 只从本插件的 `config.json` 读凭据，**不读** pcrjjc2 的 `account.json`。
- `config.json.example` 同步加 `game` 段（全部留空/默认）。

### 运行时状态

- `~/.hoshino/pcr_query/device.json`：首次启动生成，之后只读。**代码不自动去搬 pcrjjc2 的那份**（跨插件读文件），迁移靠 README 里一条 `cp`。
- `~/.hoshino/pcr_query/version.txt`：缺失用 `11.7.2`；服务器提示过期时改写。

### 日志与安全

- 登录日志只打掩码（`_mask`）；密码、`access_key`、请求体一律不进日志。
- `challenge` / `gt` / `gt_user_id` 可以进日志（无害）；`validate` 不进日志。

### 有意的行为差异（实现时确认）

以下几处与旧实现不同，都是实现时确认下来、**有意**保留的差异：

1. **登录失败最多试 3 次、只通知一次**：旧实现 `while True` 无限重试、每次都私聊超管，凭据填错时一次查询就永久挂死。「登录失败给出可读原因」与无限循环天然互斥（永远等不到最后一个错误），所以改成 3 次封顶，失败时把**最后一次**的错误通知超管一次，再抛给当次查询。
2. **昵称与签名里的换行折成空格**：一个账号不能靠昵称 / 签名里的换行把整条消息的排版拆掉。
3. **`princess_knight_rank_total_exp` 非数字按 0 处理**：旧实现会抛异常，现在与「字段缺失」一样降级成最低档，不让一个脏字段搞挂整次查询。
4. **响应不是 dict 时渲染 `查询数据格式异常`**：旧实现直接抛 `TypeError`，现在同样不抛异常，给一句可读的降级文案。
5. **`SUPERUSERS` 为空时过码立刻失败（可读报错）**：不会挂在原地等一个没人能发的 validate。这是「不卡住登录流程」的读法：卡住的反义词是立刻失败，不是无限等待。

## Testing Decisions

**什么算好测试**

- 只断言外部行为：给定一份 `get_profile` 响应与注入的名字解析，断言产出的文本。
- 零网络、零 bot、零真实状态文件。
- 初稿的决定是「`game/` 与过码链**不写自动化测试**，交 import 冒烟 + 真机验证」。实现时发现注入比预想的便宜：`game/` 侧的外部依赖本来就得为「脱离 bot 单独跑」做成注入参数，测试只是把这些参数换成桩。于是这条决定被**推翻**：`game/` 现在有自动化测试（配置回退、状态目录与版本号、客户端接线与 `ApiException` 延迟暴露、过码链三段），注入的接缝是 `fetch`（打码队列 HTTP）、`sleep`（轮询与排队等待）、`clock`（等回填的超时判断）、`solver`（自动过码）、`path` / `state_dir`（配置文件与状态目录位置）、`warn`（配置回退的 warning）。不注入就没有测试可写：真打码队列、真 10 分钟等待、真家目录状态文件都不能进 CI。

**接缝**

1. `profile.text.generate_profile_text(data, name_of=…, filt=…)`——纯函数，参数注入，pytest 不需要 hoshino。
2. `profile.rank.query_knight_exp_rank(exp)`——纯函数，读随模块一起迁入的经验表。
3. `game.make_client(..., state_dir=…, notify=…, captcha_verifier=…)` 与 `game.captcha` 的 `fetch` / `sleep` / `clock` / `solver` 注入（见上一条），以及 `game.config.load_game_config(path=…, warn=…)`。

**fixture**

- 进仓库的是一份**契约 fixture**——一份 `get_profile` 响应样本，键取旧实现排版与画图模块真实读到的每一个字段，形状取那些读者代码要求的形状（推图进度是 `[区, 关, "30-1"]`、深域是 dict 列表、支援位元素含 `position` 与 `unit_data`）。
- 为什么不是真实响应：开发机连不上游戏 API（见 Further Notes），也捞不到日志。契约 fixture 至少把「读者要求的形状」钉死；等以后有真货，用一个抓取脚本抓一份覆盖同名文件即可，**测试不用改**。
- 抓取脚本：读 `config.json` 的 `game` 段登录、调一次 `/profile/get_profile`、把响应写进 fixture 文件；不含任何硬编码凭据。

**用例**

- 完整 fixture → 逐段断言（昵称行、战力行、公会行、签名行、看板角色行、冒险三行、竞技场两行、支援六行、深域行、公主骑士行、viewer_id 分组）。
- 空 dict / `user_info` 缺失 / 字段为 `None` → 不抛异常、降级 `?` / `未知`。
- `_quest_text` 三种形状：`[区, 关, "30-1"]`、不足 3 元素、字符串。
- 支援位：缺项 → 「未设置」；`position` 非法 → 跳过；`unit_data` 缺失 → 仍出名字与 `?`。
- 深域：`clear_count` = 0 / 1 / 10 / 11 / `None` / `"12"` → 未通关 / 1-1 / 1-10 / 2-1 / 未通关 / 2-2。
- 公主骑士：0、档位中值、超上限、负数。
- 注入生效：`name_of` 返回固定名、`filt` 为恒等函数时，输出用的是注入值。

**先例**

沿用 `pytest.ini`（`--confcutdir=tests` + `pythonpath=.`）：测试只 import `profile.*` / `clan.*`，绝不 import 仓库根的 `__init__.py`（它 import hoshino）。

## Out of Scope

- **图片版整批**：`create_img.py`、`fonts/`、`img/`、PIL、深域图、`查询头像框` / `更换头像框` / `frame.json`、`detail_query_mode` 配置。
- **绑定与竞技场**：`binds.json`、`竞技场绑定` / `竞技场查询` / `竞技场历史` / 订阅开关 / `查询群数` / `查询竞技场订阅数` / `清空竞技场订阅`。
- **本地 `/geetest` 页面**：Quart blueprint、`geetest/geetest.html`、jinja2 / quart 依赖、`hoshino.config.public_address` 配置。
- `详细查询文字` 后缀；`detail_query_mode`。
- `pcrjjc2` 仓库的任何改动（部署侧自行摘注册）。
- 多区服 / 台服。
- 别人 uid 的权限限制（谁都能查任何人）。
- 自动把 pcrjjc2 的 `device.json` / `version.txt` / `account.json` 搬过来（由 README 的一条 `cp` 承担）。

## Further Notes

**已知事实（勿重复调研）**

- 开发机连不上游戏 API：`le1-prod-all-gs-gzlj.biligame.net` 三次尝试均 `000`，代理隧道建好后 TLS 握手被掐（`SSL_ERROR_SYSCALL`），本地 DNS 也不解析该域；对照 `line1-sdk-center-login-sh.biligame.net` 与 `pcrd.tencentbot.top` 均 200。
- `pcrjjc2/` 里没有任何 `get_profile` 响应样本或运行日志可捞（只有源码 + `config.json` / `binds.json`(空) / `device.json` / `account.json` / `version.txt` / `frame.json`）。
- 本机 Python 3.12 缺 `msgpack` / `pycryptodome` / `python-dateutil` / `zhconv`（跑登录要它们）；`requests`、`Pillow` 已有。
- `login1` 返回 `200000` 才是二次验证；`data_headers['store_url']` 说明 `APP-VER` 过期；`callapi` 已带 `timeout=10`；2026-11 起 IV 从 `ha4nBYA2APUD6Uv1` 换成 `7Fk9Lm3Np8Qr4Sv2`（保留 `LEGACY_IV` 兜底）。
- `pcrjjc2/account.json` 里是**明文密码**；迁移后进 `config.json`（已在 `.gitignore`）。
- `device.py` 明确警告：换指纹等于换一台新手机，更容易触发风控——所以并存期复用同一份指纹。

**部署 / 迁移步骤（README 必写）**

1. `MODULES_ON` 加 `pcr-query`。
2. 摘掉 pcrjjc2 侧的 `详细查询` 与 `/pcrval` 注册（或整个插件不加载）。
3. `mkdir -p ~/.hoshino/pcr_query && cp pcrjjc2/device.json pcrjjc2/version.txt ~/.hoshino/pcr_query/`（同一账号沿用同一指纹）。
4. 把 `account` / `password` 抄进 `pcr-query/config.json` 的 `game` 段。
5. 重启 bot，确认日志里没有 `Service name "详细查询" already exist!`。

**验收**

`pytest` 全绿 → 真机 import 冒烟（`Service('详细查询')` 不重名、cron 无新增）→ 真机 `详细查询 <uid>` 出文字版 → 人为触发一次二次验证，验证「自动过码 → 在线链接 → `/pcrval`」整条链路。

**已知风险**

并存期两个插件用同一账号、同一指纹各自登录（两个会话）。风控后果无法从代码判断，已接受。

**术语**

`账号详情`、`viewer_id`、`游戏登录态`、`设备指纹`、`二次验证`、`过码` 见 `GLOSSARY.md`；「为什么一个查询插件里要装一整套游戏登录」见 ADR-0002。
