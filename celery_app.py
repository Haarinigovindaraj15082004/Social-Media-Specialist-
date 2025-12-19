from celery import Celery
import os, ssl
import certifi
from dotenv import load_dotenv

load_dotenv(override=True)

BROKER = os.getenv("CELERY_BROKER_URL") or os.getenv("REDIS_URL")
BACKEND = os.getenv("CELERY_RESULT_BACKEND") or BROKER

celery = Celery("soshie", broker=BROKER, backend=BACKEND, include=["tasks.heavy"])

if (BROKER or "").startswith("rediss://") or (BACKEND or "").startswith("rediss://"):
    ssl_ctx = {
        "ssl_cert_reqs": ssl.CERT_REQUIRED,
        "ssl_ca_certs": certifi.where(),
    }
    celery.conf.broker_use_ssl = ssl_ctx
    celery.conf.redis_backend_use_ssl = ssl_ctx

celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone=os.getenv("SCHEDULER_TIMEZONE", "Asia/Kolkata"),
    enable_utc=True,
)

# to run celery worker
# python -c "from dotenv import load_dotenv; load_dotenv(); import os,redis; r=redis.from_url(os.getenv('REDIS_URL')); print('PING:', r.ping())"
# celery -A celery_app:celery worker --loglevel=info --pool=solo