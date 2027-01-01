from django.contrib import admin

from digest.models import (
    AppSetting,
    Article,
    ArticleSource,
    Category,
    RefreshRun,
    SavedArticle,
    Source,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "sort_order")
    ordering = ("sort_order", "name")


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "source_type", "enabled", "status", "last_successful_fetch_at")
    list_filter = ("status", "enabled", "category", "source_type")
    search_fields = ("name", "feed_url")


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "publisher_name", "category", "published_at", "fetched_at")
    list_filter = ("category", "publisher_name")
    search_fields = ("title", "description", "publisher_name")


@admin.register(ArticleSource)
class ArticleSourceAdmin(admin.ModelAdmin):
    list_display = ("article", "source", "discovered_at")


@admin.register(SavedArticle)
class SavedArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "publisher_name", "category_name", "saved_at")
    search_fields = ("title", "publisher_name")


@admin.register(AppSetting)
class AppSettingAdmin(admin.ModelAdmin):
    list_display = ("user_name", "refresh_interval_minutes", "default_sort", "date_format", "updated_at")


@admin.register(RefreshRun)
class RefreshRunAdmin(admin.ModelAdmin):
    list_display = ("id", "trigger", "status", "sources_checked", "articles_added", "errors_count", "started_at")
