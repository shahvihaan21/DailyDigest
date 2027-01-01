from django.contrib import admin
from django.urls import include, path, re_path

from digest import views as digest_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("digest.urls")),
    path("", digest_views.serve_index, name="home"),
    path("favicon.ico", digest_views.serve_favicon, name="favicon"),
    re_path(r"^(?P<subpath>(?:css|js|assets)/.+)$", digest_views.serve_frontend_asset, name="frontend_asset"),
]
