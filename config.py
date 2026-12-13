import os

BOT_TOKEN = os.environ["BOT_TOKEN"]        # упадёт с понятной ошибкой, если не задан
TELEGRAM_CHAT_ID = int(os.environ["CHAT_ID"])

# Максимум сообщений за один запуск (защита от спама при первом запуске).
# Остальные объявления помечаются как "уже виденные" и не приходят.
MAX_MESSAGES_PER_RUN = 10

# Файл состояния: лежит в репозитории, коммитится обратно после каждого запуска
STATE_FILE = "state.json"

SEARCHES = {
    "otodom_warszawa_multi": (
        "https://www.otodom.pl/pl/wyniki/sprzedaz/mieszkanie/wiele-lokalizacji"
        "?limit=36&ownerTypeSingleSelect=ALL&priceMax=1290000&areaMin=50"
        "&daysSinceCreated=3&floorsNumberMax=7"
        "&roomsNumber=%5BTWO%2CTHREE%2CFOUR%2CFIVE%5D"
        "&locations=%5Bmazowieckie%2Fwarszawa%2Fwarszawa%2Fwarszawa%2Fmokotow"
        "%2Cmazowieckie%2Fwarszawa%2Fwarszawa%2Fwarszawa%2Fursynow%2Fkabaty"
        "%2Cmazowieckie%2Fwarszawa%2Fwarszawa%2Fwarszawa%2Fzoliborz%2Fstary-zoliborz"
        "%2Cmazowieckie%2Fwarszawa%2Fwarszawa%2Fwarszawa%2Fsrodmiescie%2Fmuranow"
        "%2Cmazowieckie%2Fwarszawa%2Fwarszawa%2Fwarszawa%2Fwola%2Fnowolipki%5D"
        "&by=DEFAULT&direction=DESC"
    ),
}

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
}
