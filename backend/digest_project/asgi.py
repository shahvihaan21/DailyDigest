import os
import sys
from pathlib import Path

from django.core.asgi import get_asgi_application

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "digest_project.settings")

django_asgi_app = get_asgi_application()

# Seed idempotently and start APScheduler when running as ASGI server
from digest.services.seed_service import seed_database  # noqa: E402
from digest.services.scheduler import start_scheduler  # noqa: E402

try:
    seed_database()
    start_scheduler()
except Exception:
    pass

application = django_asgi_app
