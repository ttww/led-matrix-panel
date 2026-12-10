"""Localized date layer and calendar formatting."""

import re

from ..layer_types import CALENDAR, Field, Module
from ..layout import Window
from .text_rendering import draw_text
from ..typography import font, font_path


NAMES = {
    "de": ("Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag",
           "Mo Di Mi Do Fr Sa So",
           "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
           "Jan Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez"),
    "en": ("Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
           "Mon Tue Wed Thu Fri Sat Sun",
           "January February March April May June July August September October November December",
           "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec"),
}


def calendar_text(now, pattern, language):
    days, short_days, months, short_months = NAMES[language]
    names = {"%A": days.split()[now.weekday()], "%a": short_days.split()[now.weekday()],
             "%B": months.split()[now.month-1], "%b": short_months.split()[now.month-1]}
    def expand(match):
        token = match.group()
        if token in names:
            return names[token]
        return now.strftime(token)
    return re.sub(r"%[%aAbBdHmMSYyIp]", expand, pattern)


def calendar(tile, window, settings, context):
    label = calendar_text(context.now, settings["format"], settings["language"])
    path = font_path(settings, context.directory)
    size = settings["size"] or tile.height
    face = font(size, path)
    if not settings["size"]:
        while size > 1 and face.getlength(label) > tile.width:
            size -= 1
            face = font(size, path)
    draw_text(tile, (tile.width // 2, tile.height // 2), label, size, path, "mm", settings, context)


DATE = Module(
    Window("calendar", "date", 4, 88, 120, 16, settings={"background": "transparent"}),
    {**CALENDAR, "format": Field("Date format", "%a, %d. %b")},
    calendar,
)
