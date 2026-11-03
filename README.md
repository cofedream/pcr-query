# pcr-query

HoshinoBot 的 PCR 查询插件：查公会——把全服会战榜单落到本地公会总表，支持按公会名片段搜索。

## 用法

```
查公会 关键词      # 按公会名搜索，支持片段（别名：搜公会 / 公会查询；最多显示 20 个）
查公会 名次        # 按名次精确查公会，如：查公会 220
刷新公会总表       # 仅限主人，手动刷新公会总表（别名：更新公会总表；约 2 分钟）
```

配置见 `config.json.example`（复制为 `config.json` 后填写），数据库位于
`~/.hoshino/pcr_query/clan_index.db`。

「查公会」（公会总表缓存 + 官方工具箱接口签名）是本项目自有的实现：最早是作者在自己
维护的 pcrjjc2 插件里写的 `clan_index` 模块，与 [cc004/pcrjjc2](https://github.com/cc004/pcrjjc2)
原项目无关，仅作为参考项目提及。

以 [AGPL-3.0](LICENSE) 开源。
