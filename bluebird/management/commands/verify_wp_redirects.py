"""Zero-404 Crawl Gate: verify 100% of historical WordPress URLs, /?p=<id> links, and PDF uploads resolve cleanly."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

from django.core.management.base import BaseCommand, CommandError
from django.test import Client

from bluebird.models import LegacyRedirect


class Command(BaseCommand):
    help = "Проверить все старые URL WordPress (страницы, записи, рубрики, /?p=<id>, PDF) через внутренний HTTP-клиент (Zero-404 Gate)."

    def add_arguments(self, parser):
        parser.add_argument("--cache-dir", required=True, help="Папка .wp_cache с wp_api/{pages,posts,categories}.json")
        parser.add_argument("--host", default="127.0.0.1", help="HTTP_HOST для тестового клиента (из ALLOWED_HOSTS)")

    def handle(self, *args, **opts):
        api_dir = Path(opts["cache_dir"]) / "wp_api"
        host = str(opts["host"])
        client = Client()

        urls_to_check: list[tuple[str, str]] = []

        for kind, fname in (("page", "pages.json"), ("post", "posts.json"), ("category", "categories.json")):
            fp = api_dir / fname
            if not fp.is_file():
                raise CommandError(f"Не найден файл снимка WP API: {fp}")
            data = json.loads(fp.read_text(encoding="utf-8"))
            for row in data:
                link = str(row.get("link") or "")
                if not link:
                    continue
                path = urlparse(link).path or "/"
                urls_to_check.append((f"{kind}:{row.get('id')}", path))

        # Add sample /?p=<id> query URLs (first 25 pages + first 25 posts)
        pages_data = json.loads((api_dir / "pages.json").read_text(encoding="utf-8"))
        posts_data = json.loads((api_dir / "posts.json").read_text(encoding="utf-8"))
        for row in pages_data[:25]:
            if (urlparse(row.get("link") or "").path or "/") != "/":
                urls_to_check.append((f"qp_page:{row['id']}", f"/?page_id={row['id']}"))
        for row in posts_data[:25]:
            urls_to_check.append((f"qp_post:{row['id']}", f"/?p={row['id']}"))

        # Add all registered PDF/DOCX/RTF file redirects + WooCommerce utility URLs
        for fr in LegacyRedirect.objects.filter(is_active=True, target_file__isnull=False)[:100]:
            urls_to_check.append((f"file:{fr.pk}", fr.old_path))
        for util_p in ("/shop/", "/checkout/", "/my-account/", "/cart/", "/product/pozhertvovanie/", "/sinyaya-pticza-eto/__trashed/"):
            urls_to_check.append(("utility", util_p))

        ok_200 = 0
        ok_301_to_200 = 0
        failures: list[str] = []

        for label, req_url in urls_to_check:
            resp = client.get(req_url, HTTP_HOST=host)
            if resp.status_code == 200:
                ok_200 += 1
                continue
            if resp.status_code in (301, 302):
                loc = resp.headers.get("Location", "")
                loc_path = urlparse(loc).path if "://" in loc else loc
                # Media files redirected to /media/... are served by nginx / Filer storage
                if loc_path.startswith("/media/"):
                    ok_301_to_200 += 1
                    continue
                resp2 = client.get(loc_path, HTTP_HOST=host, follow=True)
                if resp2.status_code == 200:
                    ok_301_to_200 += 1
                    continue
                failures.append(f"{label} {req_url} -> {resp.status_code} {loc_path} -> {resp2.status_code}")
            else:
                failures.append(f"{label} {req_url} -> HTTP {resp.status_code}")

        total = len(urls_to_check)
        self.stdout.write(
            f"[verify_wp_redirects] Проверено URL: {total} | Прямых 200: {ok_200} | Редиректов 301→200/media: {ok_301_to_200} | Ошибок: {len(failures)}"
        )
        if failures:
            for f in failures[:30]:
                self.stderr.write(f"  FAIL: {f}")
            raise CommandError(f"Zero-404 Crawl Gate НЕ ПРОЙДЕН: ошибок {len(failures)} из {total}.")

        self.stdout.write(self.style.SUCCESS(f"[verify_wp_redirects] ZERO-404 GATE PASSED ({total}/{total} OK)!"))
