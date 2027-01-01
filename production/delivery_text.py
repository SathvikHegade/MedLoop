"""Closed training template catalogue. Times are from courier observations only."""

import os
from datetime import timedelta, timezone
from math import ceil

IST = timezone(timedelta(hours=5, minutes=30))
AREAS = {
    "Indiranagar": "ಇಂದಿರಾನಗರ",
    "Domlur": "ದೊಮ್ಮಲೂರು",
    "Ulsoor": "ಹಲಸೂರು",
    "Koramangala": "ಕೋರಮಂಗಲ",
    "Jayanagar": "ಜಯನಗರ",
}
COPY = {
    "pack": ("Ready for collection.", "ಸಂಗ್ರಹಿಸಲು ಸಿದ್ಧವಾಗಿದೆ."),
    "dispatch": ("Out for delivery.", "ವಿತರಣೆಗೆ ಹೊರಟಿದೆ."),
    "retry": ("Delivery reattempt.", "ಮತ್ತೆ ವಿತರಣೆಗೆ ಹೊರಟಿದೆ."),
    "move": ("Out for delivery.", "ವಿತರಣೆಗೆ ಹೊರಟಿದೆ."),
    "delay": ("Delivery delayed.", "ವಿತರಣೆ ವಿಳಂಬವಾಗಿದೆ."),
    "fail": ("Delivery attempt unsuccessful.", "ವಿತರಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ."),
    "partial": (
        "Partial delivery. Some packs are still outstanding.",
        "ಭಾಗಶಃ ವಿತರಣೆಯಾಗಿದೆ. ಉಳಿದವು ಇನ್ನೂ ತಲುಪಿಲ್ಲ.",
    ),
    "deliver": ("Delivered.", "ವಿತರಿಸಲಾಗಿದೆ."),
    "cancel": ("Cancelled.", "ರದ್ದಾಗಿದೆ."),
}
MOVING = ("dispatch", "retry", "move", "delay")


def stamp(value):
    return value.astimezone(IST).strftime("%d/%m %H:%M") + " IST"


def compose(ref, kind, language, area, seen, eta, source, now):
    kn = language == "Kannada"
    msg = f"MedLoop {ref}. " + COPY[kind][kn]
    if kind not in MOVING:
        return msg
    if not area or not seen:
        return msg + (" ಸ್ಥಳದ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ." if kn else " Location unavailable.")
    where = AREAS.get(area, area) if kn else area
    msg += (
        f" ಕೊನೆಯ ವರದಿ: {where} ಬಳಿ, {stamp(seen)}."
        if kn
        else f" Last reported near {where}, {stamp(seen)}."
    )
    minutes = int(os.getenv("DELIVERY_" + source.upper() + "_FRESH_MINUTES", "15"))
    if eta and eta > now and now - seen <= timedelta(minutes=minutes):
        msg += f" ಅಂದಾಜು ಆಗಮನ {stamp(eta)}." if kn else f" Estimated arrival {stamp(eta)}."
    return msg


def segments(text):
    # The closed English catalogue uses only the single-septet GSM alphabet.
    if text.isascii() and not any(ch in text for ch in "`"):
        size = len(text) + sum(ch in "^{}\\[~]|€" for ch in text)
        return 1 if size <= 160 else ceil(size / 153)
    units = len(text.encode("utf-16-le")) // 2
    return 1 if units <= 70 else ceil(units / 67)
