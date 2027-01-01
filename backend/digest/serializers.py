from rest_framework import serializers

from digest.models import AppSetting, Article, Category, SavedArticle, Source


class CategorySerializer(serializers.ModelSerializer):
    article_count = serializers.IntegerField(read_only=True, default=0)
    active_source_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = ["id", "name", "description", "sort_order", "article_count", "active_source_count"]


class SourceOutSerializer(serializers.ModelSerializer):
    category_id = serializers.CharField(source="category.id", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    article_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Source
        fields = [
            "id",
            "name",
            "homepage_url",
            "feed_url",
            "category_id",
            "category_name",
            "feed_type",
            "source_type",
            "language",
            "country",
            "enabled",
            "status",
            "last_fetched_at",
            "last_successful_fetch_at",
            "last_verified_at",
            "last_http_status",
            "last_error",
            "notes",
            "article_count",
            "created_at",
            "updated_at",
        ]


class SourceCreateSerializer(serializers.Serializer):
    id = serializers.CharField(max_length=80, required=False, allow_blank=True)
    name = serializers.CharField(min_length=1, max_length=160)
    homepage_url = serializers.CharField(max_length=500, required=False, default="", allow_blank=True)
    feed_url = serializers.CharField(max_length=1000, required=False, default="", allow_blank=True)
    category_id = serializers.CharField(min_length=1, max_length=64)
    feed_type = serializers.ChoiceField(choices=["rss", "atom"], default="rss")
    source_type = serializers.ChoiceField(
        choices=["editorial", "official", "research", "discovery"], default="editorial"
    )
    language = serializers.CharField(max_length=16, required=False, default="en")
    country = serializers.CharField(max_length=16, required=False, default="", allow_blank=True)
    enabled = serializers.BooleanField(required=False, default=False)
    notes = serializers.CharField(max_length=1000, required=False, default="", allow_blank=True)


class SourceUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=1, max_length=160, required=False)
    homepage_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    feed_url = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    category_id = serializers.CharField(min_length=1, max_length=64, required=False)
    feed_type = serializers.ChoiceField(choices=["rss", "atom"], required=False)
    source_type = serializers.ChoiceField(choices=["editorial", "official", "research", "discovery"], required=False)
    language = serializers.CharField(max_length=16, required=False)
    country = serializers.CharField(max_length=16, required=False, allow_blank=True)
    enabled = serializers.BooleanField(required=False)
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)


def serialize_article(article: Article, saved_urls: set[str]) -> dict:
    also_seen = [
        assoc.source.name
        for assoc in article.source_associations.all()
        if assoc.source_id != article.source_id
    ]
    return {
        "id": article.id,
        "source_id": article.source_id,
        "category_id": article.category_id,
        "category_name": article.category.name if article.category else "",
        "source_type": article.source.source_type if article.source else "editorial",
        "homepage_url": article.source.homepage_url if article.source else "",
        "title": article.title,
        "original_url": article.original_url,
        "canonical_url": article.canonical_url,
        "description": article.description,
        "excerpt": article.excerpt,
        "guid": article.guid,
        "publisher_name": article.publisher_name,
        "also_seen_in": also_seen,
        "published_at": article.published_at.isoformat() if article.published_at else None,
        "fetched_at": article.fetched_at.isoformat() if article.fetched_at else None,
        "is_saved": article.canonical_url in saved_urls,
    }


class BookmarkCreateSerializer(serializers.Serializer):
    article_id = serializers.IntegerField()


class BookmarkOutSerializer(serializers.ModelSerializer):
    article_id = serializers.IntegerField(source="article.id", read_only=True, allow_null=True)

    class Meta:
        model = SavedArticle
        fields = [
            "id",
            "article_id",
            "canonical_url",
            "original_url",
            "title",
            "description",
            "excerpt",
            "publisher_name",
            "category_id",
            "category_name",
            "published_at",
            "saved_at",
        ]


class SettingsOutSerializer(serializers.ModelSerializer):
    class Meta:
        model = AppSetting
        fields = [
            "user_name",
            "refresh_interval_minutes",
            "default_sort",
            "date_format",
            "default_category",
            "article_opening_behavior",
            "excerpt_style",
            "updated_at",
        ]


class SettingsUpdateSerializer(serializers.Serializer):
    user_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    refresh_interval_minutes = serializers.IntegerField(min_value=10, max_value=1440, required=False)
    default_sort = serializers.ChoiceField(choices=["newest", "oldest"], required=False)
    date_format = serializers.ChoiceField(choices=["relative", "absolute", "both"], required=False)
    default_category = serializers.CharField(max_length=64, required=False)
    article_opening_behavior = serializers.ChoiceField(choices=["new_tab", "same_tab"], required=False)
    excerpt_style = serializers.ChoiceField(choices=["concise", "full"], required=False)
