# 迁移「详细查询图」（图片版整批）

Status: ready-for-agent
Type: spec
Branch: feat/migrate-detail-image
Revised: 2026-12-03 —— 头像框相关指令不迁，图片固定 `color.png`（见 issue 02 的 Comments）

## Problem Statement

「详细查询」的文字版已经迁进 pcr-query（见 `.scratch/migrate-detail-query/`），但
`详细查询图 <uid>` 目前只回一句「图片版还没迁进来，先给你文字版」。旧实现
（pcrjjc2 的 `create_img.py` + `img/` + `fonts/`）能出三张图：

1. **资料卡**：昵称 / 等级 / 战力 / 公会 / 签名 / 看板角色 / 最后登录 / 区服 /
   推图 / 双场 / 角色数 / 剧情 / 露娜塔 / viewer_id；
2. **支援图**：好友、地下城、战队共六个支援位；
3. **深域图**：五属性通关进度 + 公主骑士经验 / RANK（数据里没有深域时跳过）。

这三张图是旧插件里群友每天在用的功能。只迁文字版等于让群友在 `详细查询图` 上
看到一条降级说明，与旧插件不对等。`查询头像框` / `更换头像框` 经确认没有实际
用处，**不迁**；图片固定用随包的 `color.png`。

## Solution

把图片版整批迁进 `profile/` 包，作为 `详细查询` 服务的第二个输出模式：

- **渲染在进程内做**：素材（`template.png` / `support.png` / `background.png` /
  `yuansu.png` / 固定头像框 / 深域图标）与 `SourceHanSansCN-Medium.otf` 随包放进
  `profile/assets/` 与 `profile/fonts/`，不依赖 pcrjjc2 目录、不调用外部图片服务。
- **角色头像借星乃本体**：默认走 `hoshino.modules.priconne.chara` 的本地缓存
  （与旧实现同一套），单个头像取不到时画灰色「?」占位，不拖垮整张卡。头像
  加载做成可注入的 async 接缝，pytest 不上网。
- **头像框固定**：资料卡 / 支援图统一用随包的 `color.png`；不迁 `查询头像框` /
  `更换头像框`，不读 pcrjjc2 的 `frame.json`。要换风格直接替换素材文件。
- **输出模式**：`详细查询图` 出图；`详细查询文字` 强制文字；不带后缀时按
  `config.json` 的 `detail_query_mode`（`text` / `image`，缺省 `text`）走。
- **失败可读**：资料卡 / 支援图生成失败回 `查询出错，图片生成失败：…`；深域图
  是附加图，失败只写日志、前两张照常发。

## User Stories

1. 作为群友，`详细查询图 1234567890123` 在同一条消息里收到资料卡 + 支援图，
   数据里有深域时再多一张深域图，而不是一句降级说明。
2. 作为群友，`详细查询 1234567890123` 默认仍是文字版，与上一批一致；服主把
   `detail_query_mode` 改成 `image` 后它默认出图。
3. 作为群友，`详细查询文字 1234567890123` 能强制文字版，即使默认模式是图片。
4. 作为群友，我不需要关心头像框：资料卡与支援图固定用随包的彩色框，没有一套
   只能预览素材、对查询没有别的用处的指令。
5. 作为群友，头像缺失、深域字段缺失、支援位没设置、签名为空时，图仍然出得来，
   只是对应位置留空 / 占位 / 跳过，而不是整条查询失败。
6. 作为服主，素材与字体随插件走，升级插件、换部署目录都不用另外准备 `img/`。
7. 作为服主，头像仍由星乃本体的 priconne 缓存提供；缺头像时只是一张灰图，
   不会让查询挂掉。
8. 作为服主，图片版依赖 Pillow；没装时 `查公会` 照常可用，`详细查询图` 回
   一句可操作的报错，而不是插件加载失败。
9. 作为运维，图片生成的异常进日志，群里只看到一行可读原因。

## Implementation Decisions

### 模块边界

- `profile/card.py`：三张图的纯渲染。对外
  - `generate_profile_images(data, load_avatar=None, name_of=None, filt=None)`
    是 async 编排：先收集需要的角色 id、并发加载头像，再把绘制丢进
    `asyncio.to_thread`，返回 `[资料卡, 支援图]` 或 `[资料卡, 支援图, 深域图]`。
  - `render_info_card` / `render_support_card` / `render_talent_card` 是同步绘制，
    接收 `avatars: {chara_id: Image | None}`，测试直接调这三个。
- `profile/mode.py`：读 `config.json` 的 `detail_query_mode`，只认 `text` /
  `image`，非法值回退 `text` 并留一条 warning。
- `profile/text.py`：把默认的 `name_of` / `filt` 改成公开名字，供 `card.py` 与
  入口复用；行为不变。
- 入口 `__init__.py`：只管指令边界、模式选择、把 `Image` 转成
  `MessageSegment`。PIL 相关 import 全部放在 handler 内延迟执行。

### 绘制

- 坐标、字号、粘贴顺序逐字照搬 `create_img.py`：资料卡 603×1097、支援图
  1902×830、深域图 1920×1080；头像 90/115、框 100/128。
- `filt`（繁转简 + 敏感词）与 `name_of`（角色名）与文字版共用同一套默认实现。
- 降级：
  - 头像缺失 / 网络失败 / 图片打不开 → 灰色方块 + 白色「?」；
  - 字段缺失 → 文字类「未知」、数字类 `?`、空签名不画；
  - 支援列表缺失 / 元素非字典 / 位置非法 → 跳过该位；
  - `unit_data` 缺失 → 仍画占位头像与「未知角色  Lv?  R?」；
  - 深域列表为空 → 不生成第三张图。
- 对旧实现的三处**有意修正**（其余逐像素对齐）：
  1. `viewer_id` 画全 13 位分组；旧实现 `_cut_str(..., 3)` 后只取前三组，末尾
     4 位被吞掉。
  2. 推图第二行画成一整段 `H… / VH…`；旧实现先画 `H… / VH` 再把
     very-hard 右对齐叠在同一坐标，把 `VH` 盖掉。
  3. 缺字段 / 缺头像不再抛异常，按上面的降级处理。
- 深域图沿用旧规则：`quest_info.talent_quest` 为空就不出这张图；公主骑士经验
  用 `profile.rank.query_knight_exp_rank` 换算，进度用
  `profile.text.talent_quest_progress`。

### 头像框（不迁）

- 资料卡与支援图固定用 `profile/assets/frame/color.png`；素材缺失时只是不贴框，
  资料卡照常生成。
- `查询头像框` / `更换头像框` / `frame.json` 不迁。旧插件里这两个指令只回一张
  框素材预览，对查询没有别的用处；维护一套按 QQ 存取的运行时状态不值得。
- 旧部署的 `~/.hoshino/pcr_query/frame.json` 不再读取，可以删除。

### 指令

- 正则改为 `^详细查询(图|文字)? ?(\d{13})?$`。
- 不带 uid → 仍回 `用法：详细查询 <13位uid>`；非 13 位输入仍静默。
- `详细查询图`：同一条消息里依次发资料卡、支援图，有深域时再加深域图。
  多张图作为独立的图片段发送，图与图之间**不插文字换行**，消息首尾也不留空行；
  文字版同理，只有正文内部的段落空行保留。
- `详细查询文字`：与 `详细查询` 的文字分支一致。
- 模式选择优先级：后缀 > `detail_query_mode` > `text`。
- 图片生成失败：`查询出错，图片生成失败：{类型} {内容}`，堆栈进日志，@ 查询人。
- Pillow 缺失：`查询出错，图片版需要 Pillow，请先安装 requirements.txt 里的依赖`。

### 依赖与素材

- `requirements.txt` 加 `Pillow`。
- 只迁 `SourceHanSansCN-Medium.otf`；`pcrcnfont.ttf` / `pcrtwfont.ttf` 旧代码里
  已注释不用，不迁。
- `assets/` 与 `fonts/` 各放一份来源说明；字体是 SIL OFL 1.1，素材来自
  [azmiao/pcrjjc_tw_new](https://github.com/azmiao/pcrjjc_tw_new)（AGPL-3.0）与
  官方美术。
- 迁入 `tools/fetch_unit_icons.py`，供部署侧预抓星乃头像缓存；脚本不参与运行时。

## Testing Decisions

- 渲染测试注入 `avatars` 与 `filt=恒等`，断言外部可见结果：
  - 三张图的尺寸 / 模式；
  - 空数据、缺字段、缺支援、缺头像不抛异常；
  - 深域为空 → 第三张为 `None`；
  - async 编排只对去重后的角色 id 调一次 `load_avatar`，异常回退占位；
  - 旧实现的两个 bug 用可断言的小函数钉住（`viewer_id_groups` 全 13 位、
    `quest_line` 同时含 `H` 与 `VH`）。
- 模式测试用临时 config：缺省 / 合法 / 非法 / 坏 JSON。
- 所有测试不联网、不启动 bot、不碰真实 `~/.hoshino`；Pillow 缺失时渲染用例
  `importorskip` 跳过，其余用例照跑。
- 渲染样张在开发机人工目检一次，确认与旧卡布局一致。

## Out of Scope

- 竞技场绑定 / 历史 / 订阅 / 会战监控 / `binds.json`；
- 本地 `/geetest` 页面与 `/pcrval`（pcr-account 已接管过码）；
- 多账号 / 台服；
- 头像框更换：`查询头像框` / `更换头像框` / `frame.json` 一概不迁，固定 `color.png`；
- 自动搬 pcrjjc2 的头像缓存（由 README 的预抓脚本承担）；
- 固定头像框之外的外观自定义（背景、配色、字体大小）。

## Further Notes

- 旧素材里 `img/template.png` 等是 RGB，渲染前统一 `convert('RGBA')`。
- 深域图标里的属性名是官方美术烧死的台服繁体（「紅焰的深域」），本批不改素材。
- 旧 `create_img.py` 通过 `hoshino.aiorequests.run_sync_func` 把绘制丢进线程；
  新实现用标准库 `asyncio.to_thread`，不依赖 hoshino 的异步包装。
- 开发机没有安装 `hoshino` / `PIL`；测试用 `uv run --with-requirements
  requirements.txt --with pytest pytest`，渲染样张用同一环境生成。
