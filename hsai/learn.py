"""自主学习：权重自对弈优化。

这里没有任何魔法，只有一件真事：

**权重自对弈优化**：在同一套牌（镜像对局）里让「候选权重」对打「基准权重」，
胜率高就采纳。这是坐标轮换爬山，不是强化学习，但它是真在优化的闭环。

必须说清楚的边界：它优化的是**本仓库模拟器里的胜率**，模拟器对卡牌效果
只建模了常见子集。所以它调出来的权重是「在这个近似环境里更能赢」，
不等于天梯胜率提升。它的价值在于：让评估函数的比例至少在内部一致、可复现，
而不是靠拍脑袋。

对手原型一律来自导入的卡组表（炉石盒子同步 / `meta import`），
不再从对局记录自举 —— 预测用的先验不该被自己的预测喂出来。
"""

from __future__ import annotations

from .advisor import WEIGHTS_PATH
from .model import DEFAULT_WEIGHTS

# 门面：函数/数据类拆到 learn_* 子模块，显式 re-export 维持原有 import 面。
# cli / test_learn 用 learn.X 模块限定访问。
from .learn_weights import (
    Report, load_weights, save_weights, load_mulligan_weights, save_mulligan_weights,
)
from .learn_optimize import (
    mirror_winrate, optimize, optimize_mulligan,
)
