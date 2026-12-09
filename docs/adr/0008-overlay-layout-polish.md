# ADR-0008 悬浮窗布局微调

## 背景
用户看了悬浮窗截图提出 6 点布局问题，已批准全部修改。「本回合偏重」只有标题没内容是默认折叠所致（`hsai/ui_theme.py:101-103` 的 `DEFAULT_COLLAPSED`），不是渲染 bug。

## 方案
1. 折叠「本回合偏重」：标题行 kicker 显示权重 tops 摘要（` · ` 连接，截到 16 字加「…」），不再往卡片塞内容直接 return；展开时保持原样。
2. 建议卡扫读：第一条标题 `TEXT→GOLD`；非第一条加 1px 分隔线并改用 `MUTED`；标题含全角括号概率时摘成右侧 `BLUE` 小标签；理由行 pady `(2,0)→(3,0)`。
3. 牌库行：`count>1` 才拼 ` ×count`，`count==1` 只显示名字。
4. 顶栏随回合变色：对局中我方 `GOLD`、对方 `BLUE`、其他 `MUTED`，同一个 `config(fg=...)`。
5. 对手预判分级：置信度 `≥0.70 GOLD`、`0.50–0.70 TEXT`、`<0.50 MUTED`（原 `0.6` 改 `0.70`）。
6. 右栏标题去掉重复张数：`display_title="牌库剩余"`；`tail` 保留供抽取率计算。

## 影响文件
- `hsai/ui_render.py`：上述 6 处渲染逻辑。
- `tests/test_deck_tooltip.py`：`×1` 期望改为纯名字。
- `tests/test_overlay_revamp.py`：新增 3 个断言用例（折叠摘要 / 牌库行 ×N / 顶栏 fg）。
- 在 `tests/test_overlay_revamp.py` 同步修正会因方案 3/6 失效的旧断言（`×1`、`牌库剩余 · 17 张`）。

## 验收
跑 `python tests/run_tests.py test_overlay_revamp test_deck_tooltip test_card_style test_audit_round12_ui test_audit_round5_engine test_deck_summary test_tag_ui test_render_smoke test_hud_table`，全绿。
辅助断言：折叠标题含 tops 摘要；`count==1` 名称无「×1」、`count==2` 含「×2」；我方回合 header_label fg=GOLD、对方回合 fg=BLUE。
