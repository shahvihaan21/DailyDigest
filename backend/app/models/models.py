from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    sources: Mapped[list["Source"]] = relationship("Source", back_populates="category")
    articles: Mapped[list["Article"]] = relationship("Article", back_populates="category")


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    homepage_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    feed_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    category_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    feed_type: Mapped[str] = mapped_column(String(24), default="rss", nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="editorial", nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    country: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="unverified", nullable=False, index=True)
    etag: Mapped[str | None] = mapped_column(String(300), nullable=True)
    last_modified: Mapped[str | None] = mapped_column(String(300), nullable=True)
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_successful_fetch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    category: Mapped["Category"] = relationship("Category", back_populates="sources")
    articles: Mapped[list["Article"]] = relationship(
        "Article", back_populates="source", cascade="all, delete-orphan"
    )
    article_associations: Mapped[list["ArticleSource"]] = relationship(
        "ArticleSource", back_populates="source", cascade="all, delete-orphan"
    )


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(600), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(600), nullable=False, index=True)
    original_url: Mapped[str] = mapped_column(String(1200), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(1200), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    guid: Mapped[str | None] = mapped_column(String(600), nullable=True, index=True)
    publisher_name: Mapped[str] = mapped_column(String(160), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    source: Mapped["Source"] = relationship("Source", back_populates="articles")
    category: Mapped["Category"] = relationship("Category", back_populates="articles")
    source_associations: Mapped[list["ArticleSource"]] = relationship(
        "ArticleSource", back_populates="article", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_articles_category_published", "category_id", "published_at"),
    )


class ArticleSource(Base):
    __tablename__ = "article_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    article: Mapped["Article"] = relationship("Article", back_populates="source_associations")
    source: Mapped["Source"] = relationship("Source", back_populates="article_associations")

    __table_args__ = (
        UniqueConstraint("article_id", "source_id", name="uq_article_source_pair"),
    )


class SavedArticle(Base):
    __tablename__ = "saved_articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("articles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    canonical_url: Mapped[str] = mapped_column(String(1200), unique=True, nullable=False)
    original_url: Mapped[str] = mapped_column(String(1200), nullable=False)
    title: Mapped[str] = mapped_column(String(600), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    publisher_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category_id: Mapped[str] = mapped_column(String(64), nullable=False)
    category_name: Mapped[str] = mapped_column(String(120), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AppSetting(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    user_name: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    refresh_interval_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    default_sort: Mapped[str] = mapped_column(String(24), default="newest", nullable=False)
    date_format: Mapped[str] = mapped_column(String(24), default="relative", nullable=False)
    default_category: Mapped[str] = mapped_column(String(64), default="all", nullable=False)
    article_opening_behavior: Mapped[str] = mapped_column(String(24), default="new_tab", nullable=False)
    excerpt_style: Mapped[str] = mapped_column(String(24), default="concise", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class RefreshRun(Base):
    __tablename__ = "refresh_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trigger: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="running", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sources_checked: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    articles_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    errors_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
