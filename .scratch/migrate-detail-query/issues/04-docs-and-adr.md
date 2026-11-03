# 04: 文档、ADR 与迁移步骤

**What to build:** 让下一个部署的人和下一个维护的人都不用猜：README 写清「详细查询」怎么用、要配什么、状态文件在哪、过码怎么走、怎么从 pcrjjc2 切过来、有哪些已知限制；ADR 记录「为什么一个查询插件里装了一整套 B 站 SDK 登录 + 设备指纹伪装」；配置示例、依赖清单、词表与实现对齐。

**Blocked by:** 02, 03

**Status:** resolved

- [x] README 新增「详细查询」一节：指令、输出包含哪些段、`详细查询图` 当前的降级行为、本批不做图片版
- [x] README 配置一节：`game` 段字段、平台与渠道的默认值、凭据不进 git、没填时的报错位置
- [x] README 状态一节：设备指纹与游戏版本落在 `~/.hoshino/pcr_query/`，仓库目录只读
- [x] README 过码一节：自动过码走第三方打码队列、失败私聊超管在线链接、`/pcrval` 回填、不提供本地网页
- [x] README 迁移步骤：`MODULES_ON` 加插件、摘掉旧插件的详细查询与回填指令注册、`cp` 设备指纹与版本文件、抄账号密码进 `game` 段、重启后确认没有重名服务断言
- [x] README 已知限制：只能靠一个游戏账号登录、没有绑定所以必须带 uid、等码期间查询不可用、与旧插件并存期双登录的风控风险
- [x] ADR：记录「游戏登录态由本插件独占」这个决定（三个选项与被放弃的两个、代价与后果、什么情况下该推翻它）
- [x] `GLOSSARY.md` 与实现一致：账号详情 / viewer_id / 游戏登录态 / 设备指纹 / 二次验证 / 过码，不残留已废弃的「绑定」
- [x] 配置示例、依赖清单、`.gitignore` 最终核对：凭据文件不进 git

## Comments

文档已落地：

- README 的「详细查询」重写成**一节**（原 `用法` / `配置` / `数据放在哪` / `与 pcrjjc2 并存` 里四处零散片段合并过去，其余处只留指针）：指令与完整输出样例、无绑定、`详细查询图` 的降级与「`详细查询文字` 不是本插件指令」、`game` 段、运行时状态、二次验证与过码链（自动过码 → 私聊所有超管在线链接 → `/pcrval`，最长 10 分钟，无本地网页 / 无 jinja2 / 无 quart、不需要公网 IP）、从 pcrjjc2 迁过来的五步、已知限制。顺带修掉前几张 ticket 留下的不实描述：本批早已不是「只出昵称 / 等级 / 战力三行」，二次验证也不是「占位实现」。查公会各节未改动。
- `docs/adr/0002-game-login-session-owned-by-plugin.md`：三个选项（跨插件复用 pcrjjc2 的登录态 / 第三方后端代取 / 自带整套登录栈并独占），前两个被否的理由、后果，以及四种应当推翻它的情形。
- `GLOSSARY.md`：六个术语对着实现复核（账号详情补齐段落、设备指纹改为「第一次查询时生成」、过码补上在线页面与 10 分钟上限、游戏登录态写明一套）；无「绑定」条目。
- 核对 `config.json.example`（`game` 段齐全、凭据留空）、`requirements.txt`（`requests` / `msgpack` / `pycryptodome` / `python-dateutil` / `zhconv`）、`.gitignore`（`config.json` 与运行时状态都不进版本库）。

README 里每条指令、路径与配置键都 grep 过实现：`^详细查询(图)? ?(\d{13})?$`、`用法：详细查询 <13位uid>`、`（图片版还没迁进来，先给你文字版）`、`还没有配置游戏账号…`、`账号正在等验证码，请稍后再试`、`查询出错，`、`版本已更新:`、`超过 600 秒没人回填 /pcrval`、`bilibili官方服务器`、支援位六个标签、`~/.hoshino/pcr_query/{device,version}`、`game/version.txt` = `11.7.2`、`pcrd.tencentbot.top`、`cc004.github.io/geetest/geetest.html`、`WAIT_TIMEOUT = 600`、`AUTO_SOLVE_ROUNDS = 5`。`pytest` 194 passed。

发现但**没有**改的偏差（属于代码而非文档，按「文档 only」留给人决定）：入口的 `detail_help` 仍写着「文字版：昵称 / 等级 / 战力」，与本批实际输出（完整段落 + 深域 + 公主骑士）不符，见 `__init__.py` 的 `detail_help`。

## 验收（集成分支 `integrate/migrate-detail-query`）

- 已验：README 里每条指令、路径、配置键都与实现对过（grep 审计清单见上一篇 Comments）；ADR-0002 与 `docs/adr/0001` 同格式；`GLOSSARY.md` 无「绑定」残留，六个新词的措辞与实现一致。
