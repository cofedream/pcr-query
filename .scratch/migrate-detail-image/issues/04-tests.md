# 04: 把图片版钉进测试

**What to build:** 渲染、降级、模式三块的行为测试。全部零网络、零 bot、零真实状态文件；Pillow 缺失时渲染用例跳过，其余照跑。

**Blocked by:** 01, 02, 03

**Status:** resolved

- [x] `tests/test_card.py`：三张图尺寸 / 模式；空数据与缺字段不抛；深域为空返回 `None`
- [x] 支援位缺失 / 非法 position / `unit_data` 缺失的降级
- [x] 头像缺失与 `load_avatar` 抛异常 → 占位，不抛
- [x] `generate_profile_images` 只对去重后的角色 id 调一次
- [x] `viewer_id_groups` 全 13 位、`quest_line` 同时含 `H` 与 `VH`
- [x] ~~`tests/test_frames.py`~~：头像框指令已去掉，测试一并删除
- [x] `tests/test_mode.py`：缺省 / 合法 / 非法 / 坏 JSON
- [x] 全量 `pytest` 绿，现有文字版与查公会测试不动

## 验收

- `uv run --with-requirements requirements.txt --with pytest pytest` 全绿。

## Comments

实现落地：

- 新增 `tests/test_card.py`（尺寸 / 降级 / 头像去重 / 两处修正 / async 编排）、
  `tests/test_mode.py`。
- 全量 `uv run --with-requirements requirements.txt --with pytest pytest` →
  213 passed；原有文字版与查公会用例未改。
