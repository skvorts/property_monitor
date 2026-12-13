"""
Состояние хранится в state.json в корне репозитория:
{
  "listings": {
    "otodom_<slug>": {"price": 850000, "first_seen": "2026-12-13T10:00:00"}
  }
}
После каждого запуска workflow коммитит файл обратно (см. monitor.yml),
таким образом "память" бота живёт в git-истории.
"""
import json
import logging
import os
from datetime import datetime, timezone

from models import Listing

log = logging.getLogger("state")


class State:
    def __init__(self, path: str):
        self.path = path
        self.data: dict = {"listings": {}}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    self.data = json.load(f)
            except (json.JSONDecodeError, OSError):
                log.warning("state.json повреждён, начинаю с чистого листа")

    def register(self, listing: Listing) -> str:
        """Возвращает 'new', 'changed' (изменилась цена) или 'seen'."""
        listings = self.data.setdefault("listings", {})
        rec = listings.get(listing.id)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        if rec is None:
            listings[listing.id] = {
                "price": listing.price,
                "first_seen": now,
            }
            return "new"

        old_price = rec.get("price")
        if listing.price is not None and old_price is not None \
                and listing.price != old_price:
            listings[listing.id]["price"] = listing.price
            return "changed"

        return "seen"

    def save(self) -> None:
        # Ограничиваем рост файла: держим максимум 500 записей
        listings = self.data.get("listings", {})
        if len(listings) > 500:
            sorted_items = sorted(
                listings.items(),
                key=lambda kv: kv[1].get("first_seen", ""),
                reverse=True,
            )
            self.data["listings"] = dict(sorted_items[:500])
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
