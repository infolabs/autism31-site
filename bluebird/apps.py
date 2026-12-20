"""Site app of БРОО «Синяя птица» (autism31.ru). Its label equals ``EDW_APP_LABEL``."""
from __future__ import annotations

import warnings

from django.apps import AppConfig


class BluebirdConfig(AppConfig):
    name = "bluebird"
    label = "bluebird"
    verbose_name = "Синяя птица"
    default_auto_field = "django.db.models.AutoField"

    def ready(self) -> None:
        from django.core.cache import cache
        from django.db import connection

        from edw.models.data_mart import DataMartModel
        from edw.models.entity import EntityModel

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                tables = set(connection.introspection.table_names())
        except Exception:
            tables = set()
        if EntityModel.materialized._meta.db_table in tables:
            return
        for facade in (EntityModel, DataMartModel):
            root = facade.materialized
            for clazz in [root] + list(root.get_all_subclasses()):
                prefix = clazz.__name__.lower()
                cache.set(f"vldt:{prefix}:tr", True, 60)
                cache.set(f"vldt:{prefix}:dm", True, 60)
