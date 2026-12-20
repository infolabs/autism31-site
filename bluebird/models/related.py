"""Materialised EDW relation models — must be imported first."""
from django.db import models

from edw.models.defaults.customer import Customer  # noqa: F401
from edw.models.related import (
    BaseAdditionalEntityCharacteristicOrMark,
    BaseDataMartPermission,
    BaseDataMartRelation,
    BaseEntityRelatedDataMart,
    BaseEntityRelation,
)
from edw.models.related.data_mart_image import BaseDataMartImage
from edw.models.related.entity_file import BaseEntityFile
from edw.models.related.entity_image import BaseEntityImage


class AdditionalEntityCharacteristicOrMark(BaseAdditionalEntityCharacteristicOrMark):
    class Meta(BaseAdditionalEntityCharacteristicOrMark.Meta):
        abstract = False


class EntityRelation(BaseEntityRelation):
    class Meta(BaseEntityRelation.Meta):
        abstract = False


class DataMartRelation(BaseDataMartRelation):
    class Meta(BaseDataMartRelation.Meta):
        abstract = False


class EntityRelatedDataMart(BaseEntityRelatedDataMart):
    key = models.CharField("Ключ блока", max_length=64, blank=True, default="", db_index=True)

    class Meta(BaseEntityRelatedDataMart.Meta):
        abstract = False


class DataMartPermission(BaseDataMartPermission):
    class Meta(BaseDataMartPermission.Meta):
        abstract = False


class EntityImage(BaseEntityImage):
    key = models.CharField("Ключ блока", max_length=64, blank=True, default="", db_index=True)

    class Meta(BaseEntityImage.Meta):
        abstract = False
        unique_together = ()
        ordering = ("order", "id")


class EntityFile(BaseEntityFile):
    key = models.CharField("Ключ блока", max_length=64, blank=True, default="", db_index=True)

    class Meta(BaseEntityFile.Meta):
        abstract = False
        unique_together = ()
        ordering = ("order", "id")


class DataMartImage(BaseDataMartImage):
    class Meta(BaseDataMartImage.Meta):
        abstract = False
