import json
import os
import sys
from pathlib import Path

import django
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "digest_project.settings")
django.setup()

from django.conf import settings as django_settings
from django.core.management import call_command
from django.db import connection
from rest_framework.test import APIClient

from digest.services.seed_service import seed_database


@pytest.fixture()
def django_db(tmp_path):
    test_db_path = tmp_path / "test_daily_digest.db"
    orig_name = django_settings.DATABASES["default"]["NAME"]
    orig_conn_name = connection.settings_dict["NAME"]
    connection.close()
    django_settings.DATABASES["default"]["NAME"] = str(test_db_path)
    connection.settings_dict["NAME"] = str(test_db_path)

    try:
        call_command("migrate", verbosity=0)

        seed_file = tmp_path / "sources.json"
        seed_payload = {
            "categories": [
                {"id": "business-economy", "name": "Business & Economy", "description": "Business news", "sort_order": 1},
                {"id": "technology-ai", "name": "Technology & AI", "description": "Tech news", "sort_order": 2},
            ],
            "sources": [
                {
                    "id": "sample-tech",
                    "name": "Sample Tech Feed",
                    "category_id": "technology-ai",
                    "homepage_url": "https://example.com/",
                    "feed_url": "https://example.com/feed.xml",
                    "feed_type": "rss",
                    "source_type": "editorial",
                    "language": "en",
                    "country": "US",
                    "enabled": False,
                    "status": "unverified",
                    "notes": "Test fixture",
                }
            ],
        }
        seed_file.write_text(json.dumps(seed_payload), encoding="utf-8")
        seed_database(seed_path=seed_file)

        yield test_db_path
    finally:
        connection.close()
        django_settings.DATABASES["default"]["NAME"] = orig_name
        connection.settings_dict["NAME"] = orig_conn_name


@pytest.fixture()
def api_client(django_db):
    return APIClient()
