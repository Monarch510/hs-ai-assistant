"""配色 / 布局常量：从 ui.py 拆出，门面会原样 re-export。

拆成单独模块是为了让渲染类只读常量，不牵出整个窗口实现。这些名字
在 ui.py 门面上必须仍能在模块级访问（测试和主题都要用）。
"""

from __future__ import annotations

import math

# 窗口默认宽度（窄一点，贴边时不挡牌桌）
DEFAULT_WIDTH = 220
# 右窗（牌库剩余）更窄：只放费用/名称/抽取率三样，少挡牌桌
DECK_WIDTH = 190
# 起手留牌：一张牌一扇小窗，四扇分别对正上方那张起手牌。
# 单窗做成一整条时压在「确认」上，也看不出哪句结论对应哪张牌。
# 只放「留/换」一个字，窄一点矮一点，别挡牌；宽度留 72 让字别贴边。
MULL_BOX_W = 72
MULL_BOX_H = 30
MULL_COUNT = 4
# 起手牌心横向位置（屏宽比例）：3 张起手重新居中、间距更大，4 张另一组，
# 位置按实际张数选 —— 用一组固定比例对不上两种布局。每张牌的纵向都贴牌底。
MULL_CENTER_X = {
    # 实测（2559×1599 全屏截图量牌心）：3 张 0.301/0.500/0.698，间距约 0.199，
    # 整体居中。旧值（1602 宽截图量的 0.148/0.472/0.791）第一张太贴左。
    3: (0.301, 0.500, 0.698),
    # 实测（2559×1599 全屏截图量牌心）：4 张 0.293/0.440/0.586/0.733，
    # 间距约 0.147，比 3 张组更密，整体居中。炉石在不同宽度下布局不是
    # 等比缩放：1690 宽截图量出来是 0.150/0.370/0.590/0.810（贴边），
    # 和全屏差很多。当前只存全屏一组，1690 窗口化会整体偏右——
    # 需要时按宽度分档再加。
    4: (0.293, 0.440, 0.586, 0.733),
}
# 纵向：牌底（火焰/冰霜标记横条）在 ~0.61，结论条贴牌底下沿放 0.63，
# 正好落在确认按钮（~0.79）上方，比旧值 0.66 更贴牌。
MULL_CENTER_Y = 0.63
# 改了布局参数就 +1：老配置文件里的宽度/字号会被忽略，位置照旧保留
LAYOUT_VERSION = 13
# 留牌小窗自己的版本：只影响四扇留牌窗的位置，不牵动左窗/牌库窗的摆位。
# 不能混用 LAYOUT_VERSION —— 那会把用户手动摆好的牌库窗一起打回默认。
MULL_LAYOUT_VERSION = 12

# 默认字号压到下限 9：右键菜单 9–16 仍能自行调大。老 window.json 里
# 存过的 12 会在布局版本升级时让位给新默认，否则「调小」对老用户不生效。
DEFAULT_FONT_SIZE = 9
FONT_MIN = 9
FONT_MAX = 16

# BG 同时是「透明键」：窗口上凡是这个颜色的像素都会被抠掉，露出下面的游戏。
# 所以它只能用在「缝隙」上（root / container / body），卡片必须用 PANEL。
BG = "#0f131a"
PANEL = "#171d26"
# 卡片的标题带比卡身亮一档，再用一条金线压边 —— 仿卡牌库的分层
PANEL_HI = "#212a36"
BORDER = "#30363d"
TEXT = "#e6edf3"
TEXT_SOFT = "#c9d1d9"
MUTED = "#8b949e"
GOLD = "#d4a340"
GREEN = "#3fb950"
RED = "#f85149"
YELLOW = "#d29922"
BLUE = "#58a6ff"

# 稀有度宝石色（照炉石卡牌库）：普通白 / 稀有蓝 / 史诗紫 / 传说橙 / 基本灰。
# 牌库行左侧 3px 竖条和详情窗描边都取这里，一眼分出这张牌值不值钱。
RARITY_COLOR = {
    "传说": "#ff8000",
    "史诗": "#a335ee",
    "稀有": "#0070dd",
    "普通": "#e8e8e8",
    "基本": "#9aa4ae",
}
# 老快照/卡库都没给稀有度时的兜底：当普通牌处理，不编一个稀有度
RARITY_EDGE = RARITY_COLOR["普通"]

# 动效的两档高亮色：底色必须留在 PANEL 系上，别把透明键 BG 铺到卡片里
GOLD_HI = "#ffe6a0"
RED_HI = "#ff8a82"

FONT = "Microsoft YaHei UI"
COLLAPSED_H = 28

# 牌库行按卡牌类型着色：扫一眼就能分出随从/法术/武器，不用读小字
TYPE_COLOR = {
    "随从": GREEN,
    "法术": BLUE,
    "武器": RED,
    "英雄": GOLD,
    "地标": YELLOW,
}

# 「本回合偏重」最多列几类：一眼扫过的信息，列多了反而要读。
WEIGHT_TOP_N = 3
# 解释行只留带实质变化的，跳过「留牌阶段：只看职业…」这类元说明。
WEIGHT_REASON_WORDS = ("加权", "降权", "偏低", "血线", "场攻", "置顶")

# 默认折叠的都是「参考性」信息；要动手的块（建议/待你选择/对战信息/留牌建议）默认摊开。
# window.json 里没有 collapsed_sections 键 = 用户从没手动改过，就用这套默认；
# 一旦用户点过标题存过这个键，就完全尊重他存的集合，不再往里塞默认项。
DEFAULT_COLLAPSED = frozenset({
    "本回合偏重", "被动计数", "克苏恩", "牌库剩余",
})
# 牌库剩余展开后一次画几行，其余靠滚轮翻 —— 不碰 _apply_geometry
# 牌库现在是独立的右窗，窗高跟着行数走，给 30 行一次显示完整副牌，不用滚
DECK_VISIBLE_ROWS = 30
# 建议卡同理：一次只画几行，一串建议不会把窗口越撑越高
ADVICE_VISIBLE_ROWS = 6


def _rgb(value: str) -> tuple[int, int, int]:
    s = value.lstrip("#")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def mix_color(a: str, b: str, t: float) -> str:
    """两个 #rrggbb 之间线性插值；只改颜色不改布局，动效循环靠它算中间色。"""
    try:
        ca, cb = _rgb(a), _rgb(b)
        f = max(0.0, min(1.0, float(t)))
    except (ValueError, TypeError, IndexError):
        return a
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * f) for x, y in zip(ca, cb))


def pulse(elapsed: float, period: float = 2.4, *, wave: str = "sine") -> float:
    """0..1 的相位值：sine 是呼吸，blink 是硬闪；period 非法就停在 0。"""
    if period <= 0:
        return 0.0
    phase = (float(elapsed) % period) / period
    if wave == "blink":
        return 1.0 if phase < 0.5 else 0.0
    return (1.0 - math.cos(2.0 * math.pi * phase)) / 2.0
