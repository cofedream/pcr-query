# 02: 二次验证过码链（自动过码 + 在线链接 + `/pcrval`）

**What to build:** `login1` 返回 `200000` 时先自动过码（`pcrd.tencentbot.top`，最多 5 轮）；自动过码不成，私聊所有 `SUPERUSERS` 一个在线验证链接，等任意超管用 `/pcrval <validate>` 回填；最多等 10 分钟。整条链不依赖本地网页、不需要公网 IP、不引入 jinja2 / quart。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 自动过码：`geetest_renew` 取 `uuid` 后轮询 `/check/{uuid}`，最多 5 轮；`queue_num` 时按 `min(queue_num, 3) * 10` 秒等待
- [ ] 自动过码成功时直接 `login2`，群里那次查询照常出结果
- [ ] 自动过码失败/异常 → 私聊**所有** `SUPERUSERS`（逐个发送、单个失败不影响其他），文案含「请打开链接完成验证」「解完把第一行 validate= 后面的内容用 /pcrval 发回来」
- [ ] 链接形如 `https://cc004.github.io/geetest/geetest.html?captcha_type=1&challenge=…&gt=…&userid=…&gs=1`，并提示「若被 TX 安全检测截断，请手动拼接链接头和链接」
- [ ] `/pcrval xxxx` 与 `pcrval xxxx` 都能回填；发送者不在 `SUPERUSERS` 里则静默忽略
- [ ] 等码期间其它查询立即收到「账号正在等验证码，请稍后再试」，不排队等锁
- [ ] 等码超过 10 分钟：放弃、清掉等码标志、把「等验证码超时」当登录失败抛给当次查询（与旧实现的无限等待不同，属于有意改良）
- [ ] `challenge` / `gt` / `gt_user_id` 可进日志，`validate` 不进日志
- [ ] 超管列表为空时只写日志，不抛异常、不卡住登录流程

## Comments
