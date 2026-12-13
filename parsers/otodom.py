"""
Парсер выдачи Otodom.

Otodom рендерит страницу Next.js и кладёт все данные выдачи в
<script id="__NEXT_DATA__" type="application/json">. Оттуда достаём
структурированные объявления без возни с HTML.

Работает с wiele-lokalizacji (несколько районов в одном запросе):
район берём из данных самого объявления.
"""
import json
import logging

from bs4 import BeautifulSoup

from models import Listing
from parsers import fetch_html

log = logging.getLogger("otodom")


def _to_int(val) -> int | None:
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def _to_float(val) -> float | None:
    try:
        return float(str(val).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _extract_items(next_data: dict) -> list[dict]:
    """Ищем список объявлений, путь может немного меняться между релизами."""
    props = next_data.get("props", {})
    pp = props.get("pageProps", {})

    data = pp.get("data") or {}
    search = data.get("searchAds") or {}
    items = search.get("items") or []
    if items:
        return items

    # Запасной путь: рекурсивно ищем первый список объектов-объявлений
    def walk(node):
        if isinstance(node, dict):
            for v in node.values():
                res = walk(v)
                if res:
                    return res
        elif isinstance(node, list) and node and isinstance(node[0], dict) \
                and "slug" in node[0] and ("totalPrice" in node[0] or "price" in node[0]):
            return node
        return None

    return walk(pp) or []


async def parse_otodom(session, url: str, district_hint: str) -> list[Listing]:
    html = await fetch_html(session, url)
    soup = BeautifulSoup(html, "lxml")
    script = soup.find("script", id="__NEXT_DATA__")
    if not script or not script.string:
        raise RuntimeError("Otodom: __NEXT_DATA__ не найден (смена формата?)")

    items = _extract_items(json.loads(script.string))
    if not items:
        raise RuntimeError("Otodom: 0 объявлений распознано (возможна блокировка)")

    listings: list[Listing] = []
    for it in items:
        try:
            slug = it.get("slug")
            if not slug:
                continue
            link = f"https://www.otodom.pl/pl/oferta/{slug}"

            price = _to_int(it.get("totalPrice"))
            area = _to_float(it.get("areaInSquareMeters"))
            rooms_raw = it.get("roomsNumber")
            rooms = _to_int(rooms_raw)
            if rooms_raw == "more":       # у Otodom бывает "more" = 5+
                rooms = 5

            images = it.get("images") or []
            if isinstance(images, list) and images:
                first = images[0]
                image_url = first.get("url") if isinstance(first, dict) else str(first)
            else:
                image_url = None

            # Локация: район из данных объявления (важно при wielu-lokalizacji)
            location = it.get("location") or {}
            if not isinstance(location, dict):
                location = {}
            address = location.get("address") or {}
            district = (
                address.get("districtName")
                or address.get("subdivisionName")
                or address.get("cityName")
                or district_hint
            )
            sub = address.get("subdivisionName") or ""
            if sub and sub != district:
                district_label = f"{district} / {sub}"
            else:
                district_label = str(district)

            listings.append(Listing(
                id=f"otodom_{slug}",
                url=link,
                title=it.get("title", ""),
                price=price,
                rooms=rooms,
                area=area,
                district=district_label,
                image_url=image_url,
                extra={
                    "market": it.get("marketType"),
                    "floor": location.get("floor"),
                    "agency": (it.get("agency") or {}).get("name")
                              if isinstance(it.get("agency"), dict) else None,
                },
            ))
        except Exception:
            log.exception("Otodom: ошибка разбора объявления")

    return listings
