"""Template context variables for БРОО «Синяя птица» public layouts."""
from __future__ import annotations

import os
from django.conf import settings


def ngo_portal_context(request) -> dict:
    return {
        "ngo_org_short": "БРОО «Синяя птица»",
        "ngo_org_full": (
            "Белгородская региональная общественная организация помощи семьям, имеющим детей "
            "с расстройствами аутистического спектра и другими ментальными нарушениями «Синяя птица»"
        ),
        "ngo_address": os.environ.get("NGO_ADDRESS", "308009, г. Белгород, проспект Богдана Хмельницкого, 50"),
        "ngo_consult_phone": os.environ.get("NGO_CONSULT_PHONE", "+7 (4722) 37-17-85"),
        "ngo_consult_phone_href": os.environ.get("NGO_CONSULT_PHONE_HREF", "tel:+74722371785"),
        "ngo_email": os.environ.get("NGO_PUBLIC_EMAIL", "autism-31@yandex.ru"),
        "ngo_requisites": {
            "ogrn": os.environ.get("NGO_OGRN", "1153100000547"),
            "inn": os.environ.get("NGO_INN", "3123369763"),
            "kpp": os.environ.get("NGO_KPP", "312301001"),
            "okpo": os.environ.get("NGO_OKPO", "22295183"),
            "account": os.environ.get("NGO_BANK_ACCOUNT", "40703810507000000331"),
            "bank": os.environ.get("NGO_BANK_NAME", "БЕЛГОРОДСКОЕ ОТДЕЛЕНИЕ N8592 ПАО СБЕРБАНК"),
            "bic": os.environ.get("NGO_BANK_BIC", "041403633"),
            "corr_account": os.environ.get("NGO_BANK_CORR", "30101810100000000633"),
        },
        "yookassa_enabled": getattr(settings, "YOOKASSA_ENABLED", False),
    }
