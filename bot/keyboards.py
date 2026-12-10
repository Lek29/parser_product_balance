"""
Клавиатуры и кнопки Telegram-бота.

Содержит функции для создания inline-клавиатур и reply-клавиатур,
используемых в боте. Callback-данные кнопок объявлены как константы
для безопасного сравнения в хэндлерах.

Для частичной фильтрации: третья кнопка главного меню,
``groups_reply_keyboard``, ``partial_threshold_inline_keyboard``,
``parse_partial_threshold_callback``. Лимиты по группам (алерты):
четвёртая кнопка меню, ``group_limit_threshold_inline_keyboard``,
``parse_group_limit_callback``. Red Bin (точечный лимит): пятая кнопка меню,
``red_bin_reply_keyboard``, ``red_bin_browse_keyboard``, ``parse_red_bin_callback``.
"""

import re
from typing import Optional, Union

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

# Callback-идентификаторы кнопок (общий фильтр)
CB_ACTUALIZE = "actualize"
CB_GET_FILTERED = "get_filtered"

# Вход в сценарий частичной фильтрации с главного inline-меню
CB_PARTIAL_START = "partial_start"

# Вход в мастер лимитов по группам (постоянные пороги, docs/fourty_role.md)
CB_GROUP_LIMIT_START = "group_limit_start"

# Вход в точечный надзор Red Bin (docs/red_bin.md)
CB_RED_BIN_START = "red_bin_start"

# Текст постоянной кнопки Start (должен точно совпадать
# с фильтром filters.Regex в handlers.py)
START_BUTTON_TEXT = "▶️ Start"


def normalize_reply_button_text(text: str) -> str:
    """
    Нормализует текст reply-кнопки для сравнения с константами.

    Убирает U+FE0F (variation selector у emoji), заменяет неразрывные и прочие
    Unicode-пробелы на обычный пробел, схлопывает пробелы — иначе «✅\\u00a0
    Применить» с клиента не совпадёт с ``PARTIAL_REPLY_APPLY_TEXT``.

    :param text: Сырой текст сообщения или подписи кнопки.
    :type text: str
    :returns: Строка для сравнения с ``PARTIAL_REPLY_*`` и именами групп.
    :rtype: str
    :side effects: Нет.
    """
    s = (text or "").replace("\ufe0f", "")
    for ch in (
        "\u00a0",
        "\u202f",
        "\u2007",
        "\u3000",
        "\t",
        "\n",
        "\r",
        "\u200b",
        "\u200c",
        "\u200d",
    ):
        s = s.replace(ch, " ")
    return " ".join(s.split())


# --- Reply: режим выбора групп (частичная фильтрация) ---
PARTIAL_REPLY_APPLY_TEXT = "✅ Применить"
PARTIAL_REPLY_CANCEL_TEXT = "❌ Отмена"

# Reply-футер в мастере лимитов по группам (выход в главное меню)
LIMIT_REPLY_MENU_TEXT = "✅ В меню"

# Пресеты порога для inline после выбора группы (reply)
PARTIAL_THRESHOLD_PRESETS: tuple[int, ...] = (0, 1, 3, 5, 10)

# Пресеты лимита для уведомлений по группе (inline после выбора группы)
GROUP_LIMIT_PRESETS: tuple[int, ...] = (10, 5, 3)

# Префикс callback выбора порога: ``pft:<индекс_группы>:<порог|x>``
PARTIAL_THRESHOLD_CB_PREFIX = "pft"
_PARTIAL_THRESHOLD_CB_RE = re.compile(r"^pft:(\d+):(\d+|x)$")

# Префикс callback лимита по группе: ``glt:<i>:10|5|3|x|c>`` (c — снять лимит)
GROUP_LIMIT_CB_PREFIX = "glt"
_GROUP_LIMIT_CB_RE = re.compile(r"^glt:(\d+):(10|5|3|x|c)$")

# Red Bin: группа ``rb:g``, раздел ``rb:b``, бренд ``rb:l``, страница ``*p``,
# назад ``rb:up``, модель ``rb:<idx>``, лимит ``rb:<idx>:10|5|3|x|c``,
# список надзора ``rb:w:<page>``, карточка ``rb:id:<id>``,
# лимит записи ``rb:id:<id>:10|5|3|x|c``.
RED_BIN_LIST_TEXT = "📋 Список"
RED_BIN_PRESETS: tuple[int, ...] = (10, 5, 3)
# shortcut: 8 кнопок на страницу; поднять, если листать длинный бренд надоело.
RED_BIN_PAGE_SIZE: int = 8
_RED_BIN_PICK_RE = re.compile(r"^rb:(\d+)$")
_RED_BIN_LIMIT_RE = re.compile(r"^rb:(\d+):(10|5|3|x|c)$")
_RED_BIN_WATCH_PAGE_RE = re.compile(r"^rb:w:(\d+)$")
_RED_BIN_WATCH_LIMIT_RE = re.compile(r"^rb:id:(\d+):(10|5|3|x|c)$")
_RED_BIN_WATCH_OPEN_RE = re.compile(r"^rb:id:(\d+)$")
_RED_BIN_PAGE_RE = re.compile(r"^rb:([gblp])p:(\d+)$")
_RED_BIN_LEVEL_RE = re.compile(r"^rb:([gbl]):(\d+)$")

# Две кнопки в ряд для названий групп (компактно и читаемо).
GROUP_BUTTONS_PER_ROW = 2


def parse_partial_threshold_callback(
    callback_data: str,
) -> Optional[tuple[int, Union[int, str]]]:
    """
    Разбирает ``callback_data`` кнопки порога частичной фильтрации.

    Формат строк: ``pft:<i>:<число>`` или ``pft:<i>:x`` (свой порог текстом).

    :param callback_data: Значение из ``CallbackQuery``.
    :type callback_data: str
    :returns: ``(индекс_группы, порог)`` или ``(индекс_группы, \"custom\")``;
              ``None`` если формат не подошёл.
    :rtype: Optional[tuple[int, Union[int, str]]]
    :side effects: Нет (чистая функция).
    """
    if not callback_data:
        return None
    m = _PARTIAL_THRESHOLD_CB_RE.match(callback_data.strip())
    if not m:
        return None
    idx = int(m.group(1))
    raw = m.group(2)
    if raw == "x":
        return (idx, "custom")
    return (idx, int(raw))


def parse_group_limit_callback(
    callback_data: str,
) -> Optional[tuple[int, Union[int, str]]]:
    """
    Разбирает ``callback_data`` кнопки лимита по группе.

    Формат: ``glt:<i>:10|5|3|x|c`` — пресеты, свой лимит текстом, снять лимит.

    :param callback_data: Значение из ``CallbackQuery``.
    :type callback_data: str
    :returns: ``(индекс_группы, порог|\"custom\"|\"clear\")`` или ``None``.
    :rtype: Optional[tuple[int, Union[int, str]]]
    """
    if not callback_data:
        return None
    m = _GROUP_LIMIT_CB_RE.match(callback_data.strip())
    if not m:
        return None
    idx = int(m.group(1))
    raw = m.group(2)
    if raw == "x":
        return (idx, "custom")
    if raw == "c":
        return (idx, "clear")
    return (idx, int(raw))


def parse_red_bin_callback(
    callback_data: str,
) -> Optional[tuple]:
    """
    Разбирает callback Red Bin.

    ``rb:g:<i>`` / ``rb:b:<i>`` / ``rb:l:<i>`` — группа, раздел, бренд.
    ``rb:gp|bp|lp|pp:<page>`` — страница того же уровня.
    ``rb:up`` — на уровень выше.
    ``rb:<idx>`` — открыть лимит товара.
    ``rb:<idx>:10|5|3|x|c`` — пресет, свой ввод или снять.
    ``rb:w:<page>`` — страница списка надзора.
    ``rb:id:<id>`` — карточка записи надзора.
    ``rb:id:<id>:10|5|3|x|c`` — лимит или снятие этой записи.
    ``rb:out:chat`` / ``rb:out:file`` — выгрузка всех лимитов.

    :param callback_data: Значение из ``CallbackQuery``.
    :type callback_data: str
    :returns: ``("group"|"brand"|"line", idx)``, ``("page", "g"|"b"|"l"|"p", page)``,
              ``("up",)``, ``("export", "chat"|"file")``, ``("pick", idx)``,
              ``("limit", idx, int|"custom"|"clear")``,
              ``("watch_page", page)``, ``("watch_open", id)``,
              ``("watch_limit", id, int|"custom"|"clear")`` или ``None``.
    :rtype: Optional[tuple]
    :side effects: Нет.
    """
    if not callback_data:
        return None
    data = callback_data.strip()
    if data == "rb:up":
        return ("up",)
    if data == "rb:add":
        return ("catalog",)
    if data == "rb:watch":
        return ("watch",)
    if data == "rb:zero":
        return ("zero_file",)
    if data == "rb:home":
        return ("home",)
    if data == "rb:out:chat":
        return ("export", "chat")
    if data == "rb:out:file":
        return ("export", "file")
    watch_limit = _RED_BIN_WATCH_LIMIT_RE.match(data)
    if watch_limit:
        raw = watch_limit.group(2)
        if raw == "x":
            watch_value: Union[int, str] = "custom"
        elif raw == "c":
            watch_value = "clear"
        else:
            watch_value = int(raw)
        return ("watch_limit", watch_limit.group(1), watch_value)
    watch_open = _RED_BIN_WATCH_OPEN_RE.match(data)
    if watch_open:
        return ("watch_open", watch_open.group(1))
    watch_page = _RED_BIN_WATCH_PAGE_RE.match(data)
    if watch_page:
        return ("watch_page", int(watch_page.group(1)))
    limited = _RED_BIN_LIMIT_RE.match(data)
    if limited:
        raw = limited.group(2)
        if raw == "x":
            value: Union[int, str] = "custom"
        elif raw == "c":
            value = "clear"
        else:
            value = int(raw)
        return ("limit", int(limited.group(1)), value)
    paged = _RED_BIN_PAGE_RE.match(data)
    if paged:
        return ("page", paged.group(1), int(paged.group(2)))
    level = _RED_BIN_LEVEL_RE.match(data)
    if level:
        kind = {"g": "group", "b": "brand", "l": "line"}[level.group(1)]
        return (kind, int(level.group(2)))
    picked = _RED_BIN_PICK_RE.match(data)
    if picked:
        return ("pick", int(picked.group(1)))
    return None


def start_keyboard() -> ReplyKeyboardMarkup:
    """
    Возвращает reply-клавиатуру с кнопкой «▶️ Start».

    Отображается после успешного ввода пароля.
    Нажатие отправляет текст START_BUTTON_TEXT, который перехватывает
    хэндлер handle_start_button и показывает полное inline-меню.

    :returns: Объект ReplyKeyboardMarkup с одной кнопкой Start.
    :rtype: ReplyKeyboardMarkup

    :example:
    >>> from bot.keyboards import start_keyboard
    >>> markup = start_keyboard()
    >>> await message.reply_text("Нажмите Start", reply_markup=markup)
    """
    keyboard = [[KeyboardButton(START_BUTTON_TEXT)]]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=False)


def remove_keyboard() -> ReplyKeyboardRemove:
    """
    Возвращает объект для скрытия reply-клавиатуры у пользователя.

    **Резерв:** в текущих потоках бота не вызывается. Предусмотрено для
    сценариев вроде явного сброса авторизации или скрытия reply-клавиатуры без
    смены текстов остальных экранов.

    :returns: Объект ReplyKeyboardRemove.
    :rtype: ReplyKeyboardRemove

    :example:
    >>> from bot.keyboards import remove_keyboard
    >>> await message.reply_text("Клавиатура скрыта",
    ...                          reply_markup=remove_keyboard())
    """
    return ReplyKeyboardRemove()


def main_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает основную inline-клавиатуру бота с тремя кнопками управления.

    Первые две кнопки — без изменений по смыслу и порядку:
    «Актуализировать остатки», «Получить отфильтрованные остатки».
    Третья — вход в частичную фильтрацию по группам.
    Четвёртая — лимиты по группам для уведомлений
    (см. ``docs/fourty_role.md``).
    Пятая — Red Bin, точечный лимит одной позиции (``docs/red_bin.md``).

    :returns: Объект InlineKeyboardMarkup для передачи в reply_markup.
    :rtype: InlineKeyboardMarkup

    :example:
    >>> from bot.keyboards import main_keyboard
    >>> markup = main_keyboard()
    >>> await message.reply_text("Выберите действие:", reply_markup=markup)
    """
    keyboard = [
        [
            InlineKeyboardButton(
                "🔄 Актуализировать остатки",
                callback_data=CB_ACTUALIZE,
            )
        ],
        [
            InlineKeyboardButton(
                "📥 Получить отфильтрованные остатки",
                callback_data=CB_GET_FILTERED,
            )
        ],
        [
            InlineKeyboardButton(
                "🔀 Частичная фильтрация",
                callback_data=CB_PARTIAL_START,
            )
        ],
        [
            InlineKeyboardButton(
                "🎚 Лимиты по группам",
                callback_data=CB_GROUP_LIMIT_START,
            )
        ],
        [
            InlineKeyboardButton(
                "🔴 Red Bin",
                callback_data=CB_RED_BIN_START,
            )
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


def groups_reply_keyboard(
    group_names: list[str],
    *,
    footer_done_text: str = PARTIAL_REPLY_APPLY_TEXT,
    footer_cancel_text: str = PARTIAL_REPLY_CANCEL_TEXT,
) -> ReplyKeyboardMarkup:
    """
    Reply-клавиатура: кнопки с именами групп и строка «Применить» / «Отмена».

    Группы размещаются по :data:`GROUP_BUTTONS_PER_ROW` в ряд. Внизу всегда
    одна строка с двумя кнопками футера (по умолчанию «Применить» и
    «Отмена» для частичной фильтрации; для лимитов передайте
    ``footer_done_text=LIMIT_REPLY_MENU_TEXT``).

    Пустой ``group_names`` допустим: останутся только служебные кнопки
    (вызывающий код обычно не показывает такую клавиатуру).

    :param group_names: Имена групп (как :func:`list_product_groups`).
    :type group_names: list[str]
    :param footer_done_text: Текст левой кнопки нижнего ряда.
    :type footer_done_text: str
    :param footer_cancel_text: Текст правой кнопки нижнего ряда.
    :type footer_cancel_text: str
    :returns: ReplyKeyboardMarkup для режима частичной фильтрации.
    :rtype: ReplyKeyboardMarkup
    :side effects: Нет (только сборка объекта разметки).
    """
    keyboard: list[list[KeyboardButton]] = []
    row: list[KeyboardButton] = []

    for name in group_names:
        row.append(KeyboardButton(name))
        if len(row) >= GROUP_BUTTONS_PER_ROW:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    keyboard.append(
        [
            KeyboardButton(footer_done_text),
            KeyboardButton(footer_cancel_text),
        ]
    )

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False,
    )


def partial_threshold_inline_keyboard(
    group_index: int,
) -> InlineKeyboardMarkup:
    """
    Inline-клавиатура пресетов порога и «Свой порог» для группы.

    ``callback_data``: ``pft:<i>:<n|x>`` — см.
    :func:`parse_partial_threshold_callback`.

    :param group_index: Индекс группы в ``UD_PARTIAL_GROUPS_ORDER``.
    :type group_index: int
    :returns: Разметка для сообщения с выбором порога.
    :rtype: InlineKeyboardMarkup
    :side effects: Нет (только сборка объекта разметки).
    """
    rows: list[list[InlineKeyboardButton]] = []
    current: list[InlineKeyboardButton] = []

    for preset in PARTIAL_THRESHOLD_PRESETS:
        cb = f"{PARTIAL_THRESHOLD_CB_PREFIX}:{group_index}:{preset}"
        current.append(
            InlineKeyboardButton(str(preset), callback_data=cb),
        )
        if len(current) >= 3:
            rows.append(current)
            current = []
    if current:
        rows.append(current)

    custom_cb = f"{PARTIAL_THRESHOLD_CB_PREFIX}:{group_index}:x"
    rows.append(
        [
            InlineKeyboardButton("✏️ Свой порог", callback_data=custom_cb),
        ]
    )

    return InlineKeyboardMarkup(rows)


def group_limit_threshold_inline_keyboard(
    group_index: int,
) -> InlineKeyboardMarkup:
    """
    Inline-клавиатура пресетов лимита (10/5/3), «Свой» и «Снять лимит».

    ``callback_data``: ``glt:<i>:<10|5|3|x|c>`` — см.
    :func:`parse_group_limit_callback`.

    :param group_index: Индекс группы в порядке мастера лимитов.
    :type group_index: int
    :returns: Разметка для сообщения с выбором лимита.
    :rtype: InlineKeyboardMarkup
    :side effects: Нет (только сборка объекта разметки).
    """
    row_presets: list[InlineKeyboardButton] = []
    for preset in GROUP_LIMIT_PRESETS:
        cb = f"{GROUP_LIMIT_CB_PREFIX}:{group_index}:{preset}"
        row_presets.append(
            InlineKeyboardButton(str(preset), callback_data=cb),
        )
    custom_cb = f"{GROUP_LIMIT_CB_PREFIX}:{group_index}:x"
    clear_cb = f"{GROUP_LIMIT_CB_PREFIX}:{group_index}:c"
    rows: list[list[InlineKeyboardButton]] = [
        row_presets,
        [InlineKeyboardButton("✏️ Свой лимит", callback_data=custom_cb)],
        [InlineKeyboardButton("🗑 Снять лимит", callback_data=clear_cb)],
    ]
    return InlineKeyboardMarkup(rows)


def red_bin_reply_keyboard() -> ReplyKeyboardMarkup:
    """
    Reply-клавиатура Red Bin: список надзора и выход в меню.

    Группа, бренд и товар выбираются inline-кнопками, не этой клавиатурой.

    :returns: Разметка с двумя кнопками.
    :rtype: ReplyKeyboardMarkup
    :side effects: Нет.
    """
    return ReplyKeyboardMarkup(
        [
            [
                KeyboardButton(RED_BIN_LIST_TEXT),
                KeyboardButton(LIMIT_REPLY_MENU_TEXT),
            ],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
    )


def red_bin_browse_keyboard(
    level: str,
    labels: list[str],
    page: int,
    *,
    back: bool,
) -> InlineKeyboardMarkup:
    """
    Одна страница кнопок каталога Red Bin.

    ``level`` — ``g`` (группа), ``b`` (раздел), ``l`` (бренд) или ``p`` (модель).
    Модель зовёт ``rb:<idx>``. Остальные уровни — ``rb:g|b|l:<idx>``.
    Листание — ``rb:gp|bp|lp|pp:<page>``. Индекс в callback
    абсолютный, не номер на странице.

    :param level: ``g``, ``b`` или ``p``.
    :type level: str
    :param labels: Подписи всех кнопок уровня, не только текущей страницы.
    :type labels: list[str]
    :param page: Номер страницы с нуля. Меньше нуля и дальше конца прижимаются.
    :type page: int
    :param back: Добавить «Назад» (на группах не нужен).
    :type back: bool
    :returns: Inline-клавиатура.
    :rtype: InlineKeyboardMarkup
    :side effects: Нет.
    """
    size = RED_BIN_PAGE_SIZE
    total = len(labels)
    pages = max(1, (total + size - 1) // size) if total else 1
    page = min(max(page, 0), pages - 1)
    start = page * size
    rows: list[list[InlineKeyboardButton]] = []
    for offset, label in enumerate(labels[start : start + size]):
        idx = start + offset
        text = label if len(label) <= 60 else label[:59] + "…"
        data = f"rb:{idx}" if level == "p" else f"rb:{level}:{idx}"
        rows.append([InlineKeyboardButton(text or "—", callback_data=data)])
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("«", callback_data=f"rb:{level}p:{page - 1}"))
    if back:
        nav.append(InlineKeyboardButton("↩️ Назад", callback_data="rb:up"))
    if start + size < total:
        nav.append(InlineKeyboardButton("»", callback_data=f"rb:{level}p:{page + 1}"))
    if nav:
        rows.append(nav)
    return InlineKeyboardMarkup(rows)


def red_bin_back_keyboard() -> InlineKeyboardMarkup:
    """
    Одна кнопка: вернуться к тексту Red Bin и трём действиям.

    :returns: Inline-клавиатура.
    :rtype: InlineKeyboardMarkup
    """
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("↩️ Назад", callback_data="rb:home")]]
    )


def red_bin_home_keyboard() -> InlineKeyboardMarkup:
    """
    Две кнопки под текстовым списком Red Bin: каталог и правка надзора.

    :returns: Inline-клавиатура.
    :rtype: InlineKeyboardMarkup
    """
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Выставить лимит", callback_data="rb:add")],
            [InlineKeyboardButton("Список надзора", callback_data="rb:watch")],
            [InlineKeyboardButton("Ушли в 0", callback_data="rb:zero")],
        ]
    )


def red_bin_watch_keyboard(rows: list[dict], page: int) -> InlineKeyboardMarkup:
    """
    Страница надзора: кнопка на каждую запись и выгрузка в xlsx.

    У пропавших из снимка к подписи добавляется «· нет». Callback несёт id.

    :param rows: Строки :func:`services.red_bin.red_bin_report_rows`, уже отсортированные.
    :type rows: list[dict]
    :param page: Страница с нуля.
    :type page: int
    :returns: Inline-клавиатура.
    :rtype: InlineKeyboardMarkup
    """
    size = RED_BIN_PAGE_SIZE
    total = len(rows)
    pages = max(1, (total + size - 1) // size) if total else 1
    page = min(max(page, 0), pages - 1)
    start = page * size
    buttons: list[list[InlineKeyboardButton]] = []
    for row in rows[start : start + size]:
        label = str(row.get("name") or "—")
        if row.get("qty") is None:
            label = f"{label} · нет"
        if len(label) > 60:
            label = label[:59] + "…"
        buttons.append([InlineKeyboardButton(label, callback_data=f"rb:id:{row['id']}")])
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("«", callback_data=f"rb:w:{page - 1}"))
    if start + size < total:
        nav.append(InlineKeyboardButton("»", callback_data=f"rb:w:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton("Скачать файл", callback_data="rb:out:file")])
    buttons.append([InlineKeyboardButton("↩️ Назад", callback_data="rb:home")])
    return InlineKeyboardMarkup(buttons)


def red_bin_watch_limit_keyboard(item_id: str) -> InlineKeyboardMarkup:
    """
    Пресеты, свой лимит и снятие для записи реестра, не для строки каталога.

    :param item_id: Id из ``red_bin.json``.
    :type item_id: str
    :returns: Inline-клавиатура.
    :rtype: InlineKeyboardMarkup
    """
    presets = [
        InlineKeyboardButton(str(preset), callback_data=f"rb:id:{item_id}:{preset}")
        for preset in RED_BIN_PRESETS
    ]
    return InlineKeyboardMarkup(
        [
            presets,
            [InlineKeyboardButton("✏️ Свой лимит", callback_data=f"rb:id:{item_id}:x")],
            [InlineKeyboardButton("🗑 Снять", callback_data=f"rb:id:{item_id}:c")],
            [InlineKeyboardButton("↩️ Назад", callback_data="rb:up")],
        ]
    )


def red_bin_limit_keyboard(index: int) -> InlineKeyboardMarkup:
    """
    Пресеты 10/5/3, свой лимит и снятие для строки поиска ``index``.

    :param index: Индекс в выдаче сессии.
    :type index: int
    :returns: Inline-клавиатура.
    :rtype: InlineKeyboardMarkup
    """
    presets = [InlineKeyboardButton(str(preset), callback_data=f"rb:{index}:{preset}") for preset in RED_BIN_PRESETS]
    return InlineKeyboardMarkup(
        [
            presets,
            [InlineKeyboardButton("✏️ Свой лимит", callback_data=f"rb:{index}:x")],
            [InlineKeyboardButton("🗑 Снять", callback_data=f"rb:{index}:c")],
            [InlineKeyboardButton("↩️ Назад", callback_data="rb:up")],
        ]
    )
