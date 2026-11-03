# 06: 文档：README、领域词汇表与 ADR

**What to build:** 一份能让新服主从零装好并正确使用「查公会」的 README（含与 pcrjjc2 并存时的切换步骤），一份钉住术语的领域词汇表，以及一篇记录「为什么自建本地公会总表而不用官方接口」的 ADR。

**Blocked by:** 04（查询文案与行为定稿）、05（日更与通知行为定稿）

**Status:** resolved

- [x] README 覆盖：功能说明、三条用法与别名、配置字段（SESSDATA 填原始值不要自行 urlencode、hour/minute 改动需重启）、数据库位置与为何与 pcrjjc2 隔离、首次使用须先刷新一次、收录范围（只含参加过最新一届会战的公会）与快照滞后一天的限制、AGPL 许可与来源声明（自有实现，与 cc004/pcrjjc2 原项目无关）
- [x] README 给出与 pcrjjc2 并存的切换步骤：把 `pcr-query` 加进 MODULES_ON、摘掉 pcrjjc2 侧的公会查询注册（避免服务重名）
- [x] 领域词汇表只收术语、不含实现细节，至少包含：公会、公会总表、届次、快照、名次、会长
- [x] ADR 记录「自建本地公会总表而非调用官方接口」：上下文（前缀匹配与精确全名匹配都搜不到片段）、被否方案、后果（每天抓取、只保留最新一届与最新快照）
- [x] 抽检 README 中的每条指令与示例输出，与实现一致（文案、截断提示、名次查询、别名）

## Comments

合并提交 `704dce4`（`integrate/migrate-clan-query`）。验收：README 的 81 条断言逐条对着实现核对，修掉 5 处不实描述（旧行数只在日志、伤害保留一位小数、负数走关键词搜索、配置告警条件、cron 时区与 misfire）；`GLOSSARY.md` 七个术语无实现细节；ADR-0001 含上下文、4 个被否方案与后果；文档未承诺任何 Out of Scope 能力。全部切片合并后 `pytest` 55 passed；代码评审（Standards/Spec 双轴）发现的六项问题已在 `64058cd` 修正、`f0affea` 合入（移除第三接缝 `clan/notify.py`、README 配置告警措辞、测试 docstring/命名、空行、`_execute` 复用）。
