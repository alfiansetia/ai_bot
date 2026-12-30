"""Resolusi nama zona waktu IANA menjadi tzinfo.

Dipakai config reminder: ``ZoneInfo`` butuh database tz sistem/paket
``tzdata`` yang tidak selalu ada (mis. Windows dev, image slim).
Untuk zona Indonesia yang umum dipakai bot ini disediakan fallback
offset tetap agar konfigurasi default tetap jalan tanpa tzdata.
"""

from datetime import timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_FALLBACK_OFFSETS = {
    "Asia/Jakarta": 7,
    "Asia/Pontianak": 7,
    "Asia/Makassar": 8,
    "Asia/Jayapura": 9,
    "UTC": 0,
    "GMT": 0,
}


def resolve_timezone(name: str) -> tzinfo:
    """Ubah nama zona waktu menjadi tzinfo; ValueError bila tidak dikenal."""
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("Nama zona waktu kosong.")
    try:
        return ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError, ModuleNotFoundError):
        hours = _FALLBACK_OFFSETS.get(cleaned)
        if hours is None:
            raise ValueError(f"Zona waktu tidak dikenal: {cleaned}") from None
        return timezone(timedelta(hours=hours), name=cleaned)
