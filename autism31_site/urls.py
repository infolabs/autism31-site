from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path

from bluebird.media_gate import ope_media_gate
from edw_publisher.views.public import not_found

admin.site.site_header = "БРОО «Синяя птица» — редакция"
admin.site.site_title = "Синяя птица"

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    path("edw/", include("edw.urls")),
    path("api/intelligence/", include("edw_intelligence.urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    urlpatterns += [path("media/<path:relpath>", ope_media_gate, name="ope-media-gate")]
urlpatterns += [path("", include("edw_publisher.urls"))]

handler404 = not_found
