"""meta 的外部卡组表导入。

门面 meta.py 保留 MetaDB / _load_dir；这里只放导入构建函数。
★ 子模块不顶层 import meta 门面：MetaDB 定义在门面上，函数内延迟回查避免成环。
"""

from __future__ import annotations

from typing import Any

from .cards import CardDB
from .meta_types import Archetype, _resolve_cards


def import_archetypes(payload: dict[str, Any], cards: CardDB, db: "MetaDB | None" = None) -> "MetaDB":
    """导入外部卡组表（例如从第三方站点导出的 json）。

    payload 形如：
        {"archetypes": [{"name": "节奏战", "class": "WARRIOR", "share": 12.5,
                         "cards": {"血帆海盗": 2, ...}}]}
    share 是使用率百分比，会被归一化成先验。
    """
    # 同上：延迟回查门面上的 MetaDB，避免子模块顶层 import 门面成环。
    from . import meta as _meta

    def _share(a: dict) -> float:
        try:
            return float(a.get("share", 1.0))
        except (TypeError, ValueError):
            return 1.0

    db = db or _meta.MetaDB([], cards)
    incoming = [a for a in (payload.get("archetypes") or []) if isinstance(a, dict)]
    total_share = sum(_share(a) for a in incoming) or 1.0
    for i, a in enumerate(incoming):
        raw_cards = a.get("cards") or {}
        resolved = _resolve_cards(raw_cards if isinstance(raw_cards, dict) else {}, cards)
        if not resolved:
            continue
        cls = (a.get("class") or "NEUTRAL").upper()
        prior = _share(a) / total_share
        db.upsert(
            Archetype(
                id=a.get("id") or f"import_{i}",
                name=a.get("name") or f"导入卡组 {i}",
                card_class=cls,
                prior=prior,
                prior_base=prior,
                cards=resolved,
                tags=list(a.get("tags") or []),
                source="import",
            )
        )
    db.normalize_priors()
    return db
