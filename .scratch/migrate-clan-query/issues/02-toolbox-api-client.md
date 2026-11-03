# 02: 工具箱接口层（签名、Cookie 编码与榜单读取）

**What to build:** 给定一份 SESSDATA，就能从官方工具箱取到「届次列表 → 某届的快照时间 → 某页榜单」这条完整链路的数据：签名可复现、Cookie 编码正确、错误按语义分类（网络类 -1、业务码透传、-101 表示凭据失效），足以支撑后续刷新与查询切片。

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] 用真实 SESSDATA 能取到届次列表；调用方能据 id 判断最新一届
- [x] 能取到某届的快照时间列表，并按时间倒序自行排序（不依赖服务端顺序）
- [x] 能取到指定页的榜单（每页 25 条），空页返回空列表而非异常
- [x] 请求参数按固定规则签名：键升序、值不编码、空值既不参与签名也不发送、时间戳为毫秒、随机 nonce 与固定 appkey 参与
- [x] SESSDATA 只出现在 Cookie 头且为 URL 编码形式，不出现在 URL、日志、异常信息里
- [x] 网络异常 / 非 JSON / 响应结构异常 → 统一为「网络类错误」；业务码非 0 时透传 code 与 message
- [x] -101 可被调用方识别为「凭据失效」，语义上区别于其它错误
- [x] 跨接口的类型差异被内部消化（届次 id 为字符串、查询时需要的 battle_id 为整数），调用方无需关心
- [x] 模块不 import hoshino/nonebot，可脱离 bot 单独运行
- [x] 单测零网络：冻结时间与随机源后断言签名确定且参数集正确、Cookie 中 SESSDATA 为编码形式、错误码语义正确

## Comments

合并提交 `cd27ba9`（`integrate/migrate-clan-query`）。验收：23 个零网络用例（冻结时间/随机源后签名确定、Cookie 中 SESSDATA 为 URL 编码、-101 语义保留）；真实调用确认届次 41 条、最新为 `1093 / 202610射手座`、该届 5 个快照、每页 25 行、`ranking_time` 为 `YYYY-MM-DD HH:MM` 字符串（故调用方按字符串倒序正确）；`clan/bili_api.py` 与原实现（作者 pcrjjc2 插件里的 `clan_index/bili_api.py`）逐字节一致。全部切片合并后 `pytest` 55 passed；代码评审（Standards/Spec 双轴）发现的六项问题已在 `64058cd` 修正、`f0affea` 合入（移除第三接缝 `clan/notify.py`、README 配置告警措辞、测试 docstring/命名、空行、`_execute` 复用）。
