# 04: 插件入口与 `详细查询` 指令

**What to build:** 注册 `Service('详细查询', bundle='pcr查询')` 与 `^详细查询(图)? ?(\d{13})?$`，把「读配置 → 登录 → 取 `/profile/get_profile` → 排版 → 发消息」串起来，并处理未配置、等码、接口异常、`详细查询图` 降级这四条分支。`/pcrval` 挂到同一个 Service。

**Blocked by:** 01, 02, 03

**Status:** ready-for-agent

- [ ] `Service('详细查询', help_=…, bundle='pcr查询')`；`sv_help` 两行（`详细查询 <uid>`、`pcrval <validate>（超管）`）
- [ ] `详细查询 1234567890123` 出文字版，成功时不 @、出错时 `at_sender=True`
- [ ] 不带 uid → `用法：详细查询 <13位uid>` + 示例，不提绑定
- [ ] `详细查询图 <uid>` → 同一条消息里先一行「（图片版还没迁进来，先给你文字版）」，再跟文字版
- [ ] `详细查询文字` 不再匹配（静默无响应，与正则一致）
- [ ] 未配置 `game.account` / `game.password` → 回「去 config.json 的 game 段填 account 与 password」，不发任何请求
- [ ] `config.json` 缺失/损坏/`game` 非对象/字段类型不对 → 回退「未配置」，留一条 warning，插件照常加载；`platform`/`channel` 缺省 2 / 1
- [ ] `ApiException` → `查询出错，{e}`；其他异常 → `查询出错，{类型名} {e}` + 堆栈进日志
- [ ] 登录与请求由一把全局 `asyncio.Lock` 串行化；等码期间新查询快速失败
- [ ] `config.json.example` 加 `game` 段（留空）；`requirements.txt` 加 `msgpack`、`pycryptodome`、`python-dateutil`、`zhconv`
- [ ] 与 `clan/` 共存：`查公会` / `查排名` / `刷新公会总表` 行为不变，`pytest` 全绿

## Comments
