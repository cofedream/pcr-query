# 06: README、ADR-0002 与词表收尾

**What to build:** 把「详细查询」写进 README（用法、配置、状态文件位置、过码链路、与 pcrjjc2 的迁移步骤、已知限制），写 ADR-0002 记录「为什么一个查询插件里装了一整套 B 站 SDK 登录 + 设备指纹伪造」，并核对 `GLOSSARY.md` 与实际实现一致。

**Blocked by:** 04, 05

**Status:** ready-for-agent

- [ ] README 新增「详细查询」一节：指令、输出包含哪些段、`详细查询图` 当前的降级行为
- [ ] README 配置一节：`game` 段字段、`platform`/`channel` 默认值、凭据不进 git
- [ ] README 数据与状态一节：`~/.hoshino/pcr_query/{device.json,version.txt}`、仓库目录只读
- [ ] README 过码一节：自动过码走 `pcrd.tencentbot.top`、失败私聊超管在线链接、`/pcrval` 回填、不提供本地 `/geetest` 页面
- [ ] README 迁移步骤：`MODULES_ON`、摘 pcrjjc2 注册、`cp device.json version.txt`、抄 `account`/`password`、重启确认无重名断言
- [ ] README 已知限制：只能靠一个游戏账号登录（无绑定，必须带 uid）、二次验证期间查询不可用、与 pcrjjc2 并存期双登录的风控风险
- [ ] `docs/adr/0002-game-login-lives-in-this-plugin.md`：为何自带登录栈（独立插件的前提、跨插件 import 的代价、被放弃的两个选项）
- [ ] `GLOSSARY.md` 与实现一致：账号详情 / viewer_id / 游戏登录态 / 设备指纹 / 二次验证 / 过码，且不残留已废弃的「绑定」
- [ ] `requirements.txt`、`config.json.example`、`.gitignore` 最终核对（`config.json` 不进 git）

## Comments
