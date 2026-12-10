import os
import sys
import threading
import time
import urllib.request

from django.apps import AppConfig


def _keep_awake(url):
    """Render's free plan sleeps after ~15 idle minutes; visiting our own public URL counts as traffic."""
    time.sleep(60)
    while True:
        try:
            urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'mindcare-keepalive'}), timeout=30).read(1)
        except Exception:
            pass
        time.sleep(240)


class ClinicConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'Clinic'

    def ready(self):
        from . import signals  # noqa: F401
        host = os.environ.get('RENDER_EXTERNAL_HOSTNAME')
        if host and 'gunicorn' in os.path.basename(sys.argv[0]) and os.environ.get('KEEP_AWAKE', 'true').lower() != 'false':
            threading.Thread(target=_keep_awake, args=(f'https://{host}/',), daemon=True, name='keep-awake').start()
