from dataclasses import dataclass, field


@dataclass
class Listing:
    id: str              # уникальный ID объявления
    url: str             # ссылка на объявление
    title: str           # заголовок
    price: int | None    # цена в zł (None = "po negocjacji" и т.п.)
    rooms: int | None    # количество комнат
    area: float | None   # площадь, м2
    district: str        # район/город (из данных объявления)
    image_url: str | None = None  # превью-фото
    extra: dict = field(default_factory=dict)  # прочее (этаж, рынок, агентство)

    @property
    def price_per_m2(self) -> int | None:
        if self.price and self.area:
            return round(self.price / self.area)
        return None
