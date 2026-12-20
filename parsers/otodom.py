import json
import logging
import re

from bs4 import BeautifulSoup

from models import Listing
from parsers import fetch_html

log = logging.getLogger("otodom")

# Цена вида "1 089 000 zł" (с неразрывными пробелами)
RE_LISTING_PRICE = re.compile(r"(\d{1,3}(?:[ \u00a0]\d{3})+)\s*zł")

PRICE_KEYS = {"totalPrice", "price", "basePrice", "amount", "value"}
LOCATION_KEYS = {"district", "districtName", "subdivision", "subdivisionName",
                 "city", "cityName", "region", "street", "addressText"}

# Маркеры «поиск ничего не нашёл» в тексте страницы (в нижнем регистре)
EMPTY_TEXT_MARKERS = ("nie znaleziono", "brak ogłoszeń", "brak wyników")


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


def _deep_find(node, predicate, max_depth: int = 8, depth: int = 0):
    """Рекурсивный поиск первого значения, удовлетворяющего predicate."""
    if depth > max_depth:
        return None
    if isinstance(node, dict):
        for k, v in node.items():
            if predicate(k, v):
                return v
        for v in node.values():
            r = _deep_find(v, predicate, max_depth, depth + 1)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = _deep_find(v, predicate, max_depth, depth + 1)
            if r is not None:
                return r
    return None


def _coerce_price(v) -> int | None:
    """Число или {'amount': ..., 'currency': 'PLN'} -> int | None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v) if v > 10000 else None   # отсекаем площади/этажи
    if isinstance(v, dict):
        num = None
        for key in ("amount", "value", "totalAmount", "basePrice"):
            cand = v.get(key)
            if isinstance(cand, (int, float)) and not isinstance(cand, bool):
                if num is None or cand < num:
                    num = cand   # если список тарифов — берём минимальную
        return int(num) if num and num > 10000 else None
    if isinstance(v, list):
        prices = [_coerce_price(x) for x in v]
        prices = [p for p in prices if p]
        return min(prices) if prices else None
    return None


def _extract_price(item: dict) -> int | None:
    # 1) Прямые поля верхнего уровня
    for key in ("totalPrice", "price", "basePrice"):
        if key in item:
            p = _coerce_price(item[key])
            if p:
                return p
    # 2) Рекурсивно: словарь с currency PLN и числовой суммой
    found = _deep_find(
        item,
        lambda k, v: isinstance(v, dict) and "currency" in v
        and str(v.get("currency", "")).upper().startswith("PLN"),
    )
    if found:
        p = _coerce_price(found)
        if p:
            return p
    # 3) Рекурсивно: любое поле с ценовым именем и большим числом
    found = _deep_find(
        item,
        lambda k, v: k in PRICE_KEYS and isinstance(v, (int, float))
        and not isinstance(v, bool) and v > 10000,
    )
    if found:
        return int(found)
    return None


def _extract_location_label(item: dict, fallback: str) -> str:
    """Собираем метку района из всех вложенных словарей с локацией.

    Ищем словарь, у которого есть district/subdivision/city, и строим
    строку вида 'Żoliborz / Sady Żoliborskie' или 'Sady Żoliborskie, Żoliborz'.
    """
    loc_node = _deep_find(
        item,
        lambda k, v: isinstance(v, dict) and ({"district", "districtName"} & set(v.keys())),
    ) or _deep_find(
        item,
        lambda k, v: isinstance(v, dict) and ({"subdivision", "subdivisionName"} & set(v.keys())),
    )

    def pick(node, *names):
        for n in names:
            val = node.get(n)
            if isinstance(val, str) and val.strip():
                return val.strip()
        return None

    if isinstance(loc_node, dict):
        city = pick(loc_node, "city", "cityName")
        dist = pick(loc_node, "district", "districtName")
        sub = pick(loc_node, "subdivision", "subdivisionName", "quarter")

        parts = []
        if sub and sub != dist:
            parts.append(sub)
        if dist:
            parts.append(dist)
        if not parts and city:
            parts.append(city)
        label = " / ".join(parts)
        if label:
            return label

    # 4) Fallback: текстовый адрес одной строкой
    addr = _deep_find(
        item,
        lambda k, v: k in ("addressText", "fullAddress") and isinstance(v, str) and len(v) > 5,
    )
    if addr:
        return addr

    return fallback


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


def _search_looks_empty(next_data: dict, html: str) -> bool:
    """True, если Otodom честно ответил «ничего не найдено» (это не ошибка)."""
    pp = (next_data.get("props") or {}).get("pageProps") or {}
    ads = (pp.get("data") or {}).get("searchAds")

    if isinstance(ads, dict) and ads:
        total = ads.get("totalResults")
        if total == 0:
            return True
        if ads.get("items") == [] and total in (None, 0):
            return True

    html_lower = html.lower()
    return any(m in html_lower for m in EMPTY_TEXT_MARKERS)


async def _fetch_price_from_listing(session, url: str) -> int | None:
    """Fallback: тянем страницу объявления и берём цену из разметки.

    Работает по паттерну '1 089 000 zł' — берём ПЕРВОЕ совпадение
    с группировкой тысяч, чтобы не зацепить случайные числа.
    """
    try:
        html = await fetch_html(session, url)
    except Exception:
        log.warning("Не удалось открыть страницу объявления для цены: %s", url)
        return None
    m = RE_LISTING_PRICE.search(html)
    if not m:
        return None
    return int(m.group(1).replace("\u00a0", "").replace(" ", ""))


async def parse_otodom(session, url: str, district_hint: str) -> list[Listing]:
    html = await fetch_html(session, url)
    soup = BeautifulSoup(html, "lxml")
    script = soup.find("script", id="__NEXT_DATA__")
    if not script or not script.string:
        raise RuntimeError("Otodom: __NEXT_DATA__ не найден (смена формата?)")

    next_data = json.loads(script.string)
    items = _extract_items(next_data)
    if not items:
        if _search_looks_empty(next_data, html):
            log.info("%s: поиск пуст — 0 объявлений (это не ошибка)", district_hint)
            return []
        raise RuntimeError(
            "Otodom: 0 объявлений распознано. Причины: viewType=map в URL "
            "(map-вид не отдаёт список в SSR), блокировка IP или смена формата"
        )

    listings: list[Listing] = []
    for it in items:
        try:
            slug = it.get("slug")
            if not slug:
                continue
            link = f"https://www.otodom.pl/pl/oferta/{slug}"

            price = _extract_price(it)
            if price is None:
                # Цена не нашлась в выдаче — достаём со страницы объявления
                log.info("%s: цены нет в выдаче, тяну страницу объявления", slug)
                price = await _fetch_price_from_listing(session, link)

            area = _to_float(it.get("areaInSquareMeters"))
            if area is None:
                area = _to_float(_deep_find(
                    it, lambda k, v: k in ("areaInSquareMeters", "area") and v))

            rooms_raw = it.get("roomsNumber")
            rooms = _to_int(rooms_raw)
            if rooms_raw == "more":       # у Otodom бывает "more" = 5+
                rooms = 5
            if rooms is None:
                rooms = _to_int(_deep_find(
                    it, lambda k, v: k == "roomsNumber" and v not in (None, "more")))

            images = it.get("images") or []
            if isinstance(images, list) and images:
                first = images[0]
                image_url = first.get("url") if isinstance(first, dict) else str(first)
            else:
                image_url = None

            # Район из данных объявления (важно при wielu-lokalizacji)
            district_label = _extract_location_label(it, district_hint)

            floor = it.get("floor")
            if floor is None:
                floor = _deep_find(it, lambda k, v: k == "floor"
                                   and isinstance(v, (int, str)) and v != "")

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
                    "floor": floor,
                    "agency": (it.get("agency") or {}).get("name")
                              if isinstance(it.get("agency"), dict) else None,
                },
            ))
        except Exception:
            log.exception("Otodom: ошибка разбора объявления")

    return listings
