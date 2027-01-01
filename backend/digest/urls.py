from django.urls import path

from digest import views

urlpatterns = [
    path("health", views.health_view, name="api-health"),
    path("categories", views.categories_view, name="api-categories"),
    path("articles/search", views.articles_search_view, name="api-articles-search"),
    path("articles", views.articles_list_view, name="api-articles-list"),
    path("articles/<int:article_id>", views.article_detail_view, name="api-article-detail"),
    path("sources", views.sources_list_create_view, name="api-sources-list"),
    path("sources/<str:source_id>/test", views.source_test_view, name="api-source-test"),
    path("sources/<str:source_id>", views.source_detail_view, name="api-source-detail"),
    path("refresh", views.refresh_view, name="api-refresh"),
    path("stats", views.stats_view, name="api-stats"),
    path("settings", views.settings_view, name="api-settings"),
    path("bookmarks/by-article/<int:article_id>", views.bookmark_delete_by_article_view, name="api-bookmark-by-article"),
    path("bookmarks/<int:bookmark_id>", views.bookmark_delete_view, name="api-bookmark-delete"),
    path("bookmarks", views.bookmarks_list_create_view, name="api-bookmarks-list"),
]
