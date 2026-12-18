"""
Django management command: probe_tvt

Ilagay bilang:  <app>/management/commands/probe_tvt.py

Gamit:
    docker compose exec django pip install pytvt requests
    docker compose exec django python manage.py probe_tvt 192.168.1.11 admin
    (hihingin ang password; o gamitin ang --password)

Read-only: walang binabago sa device.
"""
import getpass
import socket

from django.core.management.base import BaseCommand

PORTS = {
    80: "HTTP",
    443: "HTTPS",
    554: "RTSP",
    6036: "TVT protocol (NVR)",
    7681: "WebSocket",
    8080: "Persistent connection",
    9008: "Data port",
}


class Command(BaseCommand):
    help = "Probe ng TVT face terminal: ports, HTTP banner, at pytvt (LAPI)"

    def add_arguments(self, parser):
        parser.add_argument("ip")
        parser.add_argument("user")
        parser.add_argument("--password", default=None)

    def handle(self, *args, **opts):
        ip, user = opts["ip"], opts["user"]
        pw = opts["password"] or getpass.getpass("Device password: ")
        self.check_ports(ip)
        self.http_banner(ip, user, pw)
        self.try_pytvt(ip, user, pw)
        self.stdout.write("\nDone. Ipadala ang output (itago ang password).")

    def check_ports(self, ip):
        self.stdout.write("\n== 1. Ports ==")
        for port, name in PORTS.items():
            s = socket.socket()
            s.settimeout(2)
            try:
                s.connect((ip, port))
                state = "OPEN"
            except Exception:
                state = "closed/filtered"
            finally:
                s.close()
            self.stdout.write(f"  {port:>5} {name:<22} {state}")

    def http_banner(self, ip, user, pw):
        self.stdout.write("\n== 2. HTTP banners ==")
        try:
            import requests
        except ImportError:
            self.stdout.write("  requests not installed, skip")
            return
        for url in (f"http://{ip}/", f"http://{ip}:8080/"):
            try:
                r = requests.get(url, auth=(user, pw), timeout=4)
                self.stdout.write(
                    f"  {url} -> {r.status_code}, Server={r.headers.get('Server')}, "
                    f"Content-Type={r.headers.get('Content-Type')}, {len(r.content)} bytes"
                )
            except Exception as exc:
                self.stdout.write(f"  {url} -> {type(exc).__name__}: {exc}")

    def try_pytvt(self, ip, user, pw):
        self.stdout.write("\n== 3. pytvt WebApiClient (LAPI) ==")
        try:
            from pytvt.webapi import WebApiClient
        except ImportError:
            self.stdout.write("  pytvt not installed: pip install pytvt")
            return
        client = WebApiClient(ip, user, pw)
        for label in ("get_supported_apis", "get_device_info"):
            fn = getattr(client, label, None)
            if fn is None:
                self.stdout.write(f"  {label}: wala sa installed version")
                continue
            try:
                self.stdout.write(f"  {label}: {fn()!r}")
            except Exception as exc:
                self.stdout.write(f"  {label}: {type(exc).__name__}: {exc}")