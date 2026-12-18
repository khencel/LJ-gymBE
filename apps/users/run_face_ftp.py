"""
Run:  python manage.py run_face_ftp
Device FTP settings (Config > Network > FTP):
  Server Address = IP ng Django server
  Port           = 2121
  User / Pass    = tugma sa FTP_USER / FTP_PASS sa ibaba
  Upload Path    = /
pip install pyftpdlib
"""
import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import FTPServer

from .models import FaceEvent

FTP_HOST = "0.0.0.0"
FTP_PORT = 2121
FTP_USER = os.environ.get("FACE_FTP_USER", "tvtdevice")
FTP_PASS = os.environ.get("FACE_FTP_PASS", "CHANGE_ME_strong_pass1!")
PASSIVE_PORTS = range(60000, 60010)
ALLOWED_DEVICE_IPS = {"192.168.1.11"}  # IP ng terminal; i-edit mo
UPLOAD_DIR = Path(getattr(settings, "MEDIA_ROOT", ".")) / "face_uploads"


def process_event(event: FaceEvent):
    """
    DITO ang validation logic mo.
    Phase 1: i-save lang at i-log.
    Phase 2: gamitin ang `face_recognition` library laban sa sarili mong
    user photos, o i-parse ang filename kung may kasamang match info.
    """
    event.note = "received"
    event.save(update_fields=["note"])


class DeviceHandler(FTPHandler):
    def on_connect(self):
        if self.remote_ip not in ALLOWED_DEVICE_IPS:
            self.close()

    def on_file_received(self, file):
        event = FaceEvent.objects.create(
            device_ip=self.remote_ip,
            filename=os.path.basename(file),
            image=file,
        )
        try:
            process_event(event)
        except Exception as exc:
            event.status = "error"
            event.note = str(exc)
            event.save()


class Command(BaseCommand):
    help = "FTP receiver para sa TVT face terminal"

    def handle(self, *args, **opts):
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        auth = DummyAuthorizer()
        auth.add_user(FTP_USER, FTP_PASS, str(UPLOAD_DIR), perm="elw")
        DeviceHandler.authorizer = auth
        DeviceHandler.passive_ports = PASSIVE_PORTS
        server = FTPServer((FTP_HOST, FTP_PORT), DeviceHandler)
        self.stdout.write(f"FTP listening on {FTP_HOST}:{FTP_PORT}")
        server.serve_forever()