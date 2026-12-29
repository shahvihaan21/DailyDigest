from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class CategoryOut(BaseModel):
    id: str
    name: str
    description: str
    sort_order: int
    article_count: int = 0
    active_source_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class SourceBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    homepage_url: str = Field(default="", max_length=500)
    feed_url: str = Field(default="", max_length=1000)
    category_id: str = Field(..., min_length=1, max_length=64)
    feed_type: Literal["rss", "atom"] = "rss"
    source_type: Literal["editorial", "official", "research", "discovery"] = "editorial"
    language: str = Field(default="en", max_length=16)
    country: str = Field(default="", max_length=16)
    enabled: bool = False
    notes: str = Field(default="", max_length=1000)


class SourceCreate(SourceBase):
    id: str | None = Field(default=None, max_length=80)


class SourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    homepage_url: str | None = Field(default=None, max_length=500)
    feed_url: str | None = Field(default=None, max_length=1000)
    category_id: str | None = Field(default=None, min_length=1, max_length=64)
    feed_type: Literal["rss", "atom"] | None = None
    source_type: Literal["editorial", "official", "research", "discovery"] | None = None
    language: str | None = Field(default=None, max_length=16)
    country: str | None = Field(default=None, max_length=16)
    enabled: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)


class SourceOut(BaseModel):
    id: str
    name: str
    homepage_url: str
    feed_url: str
    category_id: str
    category_name: str = ""
    feed_type: str
    source_type: str
    language: str
    country: str
    enabled: bool
    status: str
    last_fetched_at: datetime | None = None
    last_successful_fetch_at: datetime | None = None
    last_verified_at: datetime | None = None
    last_http_status: int | None = None
    last_error: str | None = None
    notes: str = ""
    article_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SourceTestResponse(BaseModel):
    source_id: str
    ok: bool
    status: str
    http_status: int | None = None
    content_type: str | None = None
    final_url: str | None = None
    redirected: bool = False
    feed_format: str | None = None
    article_count: int = 0
    has_titles: bool = False
    has_urls: bool = False
    has_dates: bool = False
    most_recent_published_at: datetime | None = None
    diagnostic: str


class ArticleOut(BaseModel):
    id: int
    source_id: str
    category_id: str
    category_name: str = ""
    source_type: str = "editorial"
    homepage_url: str = ""
    title: str
    original_url: str
    canonical_url: str
    description: str | None = None
    excerpt: str | None = None
    guid: str | None = None
    publisher_name: str
    also_seen_in: list[str] = Field(default_factory=list)
    published_at: datetime | None = None
    fetched_at: datetime
    is_saved: bool = False

    model_config = ConfigDict(from_attributes=True)


class ArticleListResponse(BaseModel):
    items: list[ArticleOut]
    total: int
    limit: int
    offset: int


class BookmarkCreate(BaseModel):
    article_id: int


class BookmarkOut(BaseModel):
    id: int
    article_id: int | None = None
    canonical_url: str
    original_url: str
    title: str
    description: str | None = None
    excerpt: str | None = None
    publisher_name: str
    category_id: str
    category_name: str
    published_at: datetime | None = None
    saved_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SettingsOut(BaseModel):
    user_name: str
    refresh_interval_minutes: int
    default_sort: Literal["newest", "oldest"]
    date_format: Literal["relative", "absolute", "both"]
    default_category: str
    article_opening_behavior: Literal["new_tab", "same_tab"]
    excerpt_style: Literal["concise", "full"]
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SettingsUpdate(BaseModel):
    user_name: str | None = Field(default=None, max_length=80)
    refresh_interval_minutes: int | None = Field(default=None, ge=10, le=1440)
    default_sort: Literal["newest", "oldest"] | None = None
    date_format: Literal["relative", "absolute", "both"] | None = None
    default_category: str | None = Field(default=None, max_length=64)
    article_opening_behavior: Literal["new_tab", "same_tab"] | None = None
    excerpt_style: Literal["concise", "full"] | None = None


class RefreshResponse(BaseModel):
    status: str
    trigger: str
    sources_checked: int = 0
    articles_added: int = 0
    errors_count: int = 0
    summary: str
    started_at: datetime | None = None
    finished_at: datetime | None = None


class StatsOut(BaseModel):
    total_articles: int
    total_saved: int
    total_sources: int
    active_sources: int
    error_sources: int
    unverified_sources: int
    disabled_sources: int
    last_refresh_at: datetime | None = None
    last_refresh_status: str | None = None
    is_refreshing: bool = False


class HealthOut(BaseModel):
    status: str
    app_name: str
    database: str
    timestamp: datetime
