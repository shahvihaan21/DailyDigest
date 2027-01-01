from django.db import models
from django.utils import timezone


class Category(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(default="", blank=True)
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = "categories"
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class Source(models.Model):
    FEED_TYPES = [("rss", "RSS"), ("atom", "Atom")]
    SOURCE_TYPES = [
        ("editorial", "Editorial"),
        ("official", "Official Announcement"),
        ("research", "Research"),
        ("discovery", "Discovery"),
    ]
    STATUS_CHOICES = [
        ("active", "Active"),
        ("error", "Error"),
        ("unverified", "Unverified"),
        ("disabled", "Disabled"),
    ]

    id = models.CharField(max_length=80, primary_key=True)
    name = models.CharField(max_length=160)
    homepage_url = models.CharField(max_length=500, default="", blank=True)
    feed_url = models.CharField(max_length=1000, default="", blank=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="sources",
        db_column="category_id",
    )
    feed_type = models.CharField(max_length=24, choices=FEED_TYPES, default="rss")
    source_type = models.CharField(max_length=32, choices=SOURCE_TYPES, default="editorial")
    language = models.CharField(max_length=16, default="en")
    country = models.CharField(max_length=16, default="", blank=True)
    enabled = models.BooleanField(default=False, db_index=True)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default="unverified", db_index=True)
    etag = models.CharField(max_length=300, null=True, blank=True)
    last_modified = models.CharField(max_length=300, null=True, blank=True)
    last_fetched_at = models.DateTimeField(null=True, blank=True)
    last_successful_fetch_at = models.DateTimeField(null=True, blank=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    last_http_status = models.IntegerField(null=True, blank=True)
    last_error = models.TextField(null=True, blank=True)
    notes = models.TextField(default="", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sources"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Article(models.Model):
    source = models.ForeignKey(
        Source,
        on_delete=models.CASCADE,
        related_name="articles",
        db_column="source_id",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="articles",
        db_column="category_id",
    )
    title = models.CharField(max_length=600)
    normalized_title = models.CharField(max_length=600, db_index=True)
    original_url = models.CharField(max_length=1200)
    canonical_url = models.CharField(max_length=1200, unique=True)
    description = models.TextField(null=True, blank=True)
    excerpt = models.TextField(null=True, blank=True)
    guid = models.CharField(max_length=600, null=True, blank=True, db_index=True)
    publisher_name = models.CharField(max_length=160)
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    fetched_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "articles"
        indexes = [
            models.Index(fields=["category", "published_at"], name="ix_articles_cat_pub"),
        ]

    def __str__(self) -> str:
        return self.title[:80]


class ArticleSource(models.Model):
    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
        related_name="source_associations",
        db_column="article_id",
    )
    source = models.ForeignKey(
        Source,
        on_delete=models.CASCADE,
        related_name="article_associations",
        db_column="source_id",
    )
    discovered_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "article_sources"
        constraints = [
            models.UniqueConstraint(fields=["article", "source"], name="uq_article_source_pair"),
        ]


class SavedArticle(models.Model):
    article = models.ForeignKey(
        Article,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="saved_records",
        db_column="article_id",
    )
    canonical_url = models.CharField(max_length=1200, unique=True)
    original_url = models.CharField(max_length=1200)
    title = models.CharField(max_length=600)
    description = models.TextField(null=True, blank=True)
    excerpt = models.TextField(null=True, blank=True)
    publisher_name = models.CharField(max_length=160)
    category_id = models.CharField(max_length=64)
    category_name = models.CharField(max_length=120)
    published_at = models.DateTimeField(null=True, blank=True)
    saved_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "saved_articles"
        ordering = ["-saved_at"]

    def __str__(self) -> str:
        return self.title[:80]


class AppSetting(models.Model):
    SORT_CHOICES = [("newest", "Newest first"), ("oldest", "Oldest first")]
    DATE_FORMAT_CHOICES = [("relative", "Relative"), ("absolute", "Absolute"), ("both", "Both")]
    OPEN_CHOICES = [("new_tab", "New tab"), ("same_tab", "Same tab")]
    EXCERPT_CHOICES = [("concise", "Concise"), ("full", "Full")]

    id = models.IntegerField(primary_key=True, default=1)
    user_name = models.CharField(max_length=80, default="", blank=True)
    refresh_interval_minutes = models.IntegerField(default=60)
    default_sort = models.CharField(max_length=24, choices=SORT_CHOICES, default="newest")
    date_format = models.CharField(max_length=24, choices=DATE_FORMAT_CHOICES, default="relative")
    default_category = models.CharField(max_length=64, default="all")
    article_opening_behavior = models.CharField(max_length=24, choices=OPEN_CHOICES, default="new_tab")
    excerpt_style = models.CharField(max_length=24, choices=EXCERPT_CHOICES, default="concise")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "app_settings"


class RefreshRun(models.Model):
    trigger = models.CharField(max_length=32, default="manual")
    status = models.CharField(max_length=24, default="running")
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    sources_checked = models.IntegerField(default=0)
    articles_added = models.IntegerField(default=0)
    errors_count = models.IntegerField(default=0)
    summary = models.TextField(default="", blank=True)

    class Meta:
        db_table = "refresh_runs"
        ordering = ["-id"]
