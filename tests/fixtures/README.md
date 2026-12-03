# 契约 fixture

`profile.json` 是一份 **`/profile/get_profile` 响应的样本**，不是真实账号数据。

它钉住的是「排版与画图模块到底读哪些字段、那些字段是什么形状」，因为开发机
连不上游戏 API，捞不到真货：

- 键 = 旧实现（`create_text.py` + `create_img.py`）真实读到的每一个字段；
- 形状 = 读者代码要求的形状：推图进度是 `[区, 关, "30-1"]` 三段列表、深域是
  `{talent_id, clear_count}` 的字典列表、支援位元素带 `position` 与 `unit_data`
  （`unit_data` 里的 `id` 是 6 位网络 id，前四位才是角色 id）。

`tests/test_card.py` 也用同一份 fixture 渲染三张图，但它只断言尺寸与降级
行为，不逐像素比对；换真实响应后图片用例不会红。

有真实账号的机器上跑一次

```
python tools/fetch_profile_fixture.py 1234567890123
```

就会用真实响应覆盖这份文件。段落顺序、六行支援位、viewer_id 分组这些**形状**
类用例不用改；但 `tests/test_profile_text.py` 里那段逐行全文期望（golden）是
针对当前这份样本写的，换成真货后那一条会红——按新数据更新一次期望即可，不要
去改排版代码。
