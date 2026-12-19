#!/usr/bin/env python3
"""Read-only release smoke check; does not log in, send messages or edit data."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree


class CheckError(RuntimeError):
    pass


class PageMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical = []
        self.description = []
        self.robots = []
        self.title = ""
        self.in_title = False
        self.structured_data = []
        self.in_json_ld = False
        self.json_ld = ""
        self.ids = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical.append(attrs.get("href"))
        if tag == "meta" and attrs.get("name") == "description":
            self.description.append(attrs.get("content"))
        if tag == "meta" and attrs.get("name") == "robots":
            self.robots.append(attrs.get("content", ""))
        if tag == "title":
            self.in_title = True
        if tag == "a":
            self.links.append(attrs.get("href", ""))
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.in_json_ld = True
            self.json_ld = ""

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "script" and self.in_json_ld:
            self.in_json_ld = False
            self.structured_data.append(json.loads(self.json_ld))

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_json_ld:
            self.json_ld += data

    def validate(self, url):
        if self.canonical != [url]:
            raise CheckError("canonical incorrecta o duplicada")
        if not self.title.strip() or len(self.description) != 1 or not self.description[0]:
            raise CheckError("título o descripción ausente")
        if not self.structured_data:
            raise CheckError("datos estructurados ausentes")
        if any("noindex" in str(value).lower() for value in self.robots):
            raise CheckError("página pública marcada noindex")


def origin(url):
    parsed = urlsplit(url)
    return parsed.scheme, parsed.netloc


class SameOriginRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if origin(req.full_url) != origin(newurl):
            raise CheckError("redirección externa inesperada")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read(base, path, method="GET"):
    url = urljoin(base, path)
    if origin(url) != origin(base):
        raise CheckError("URL externa inesperada")
    opener = build_opener(SameOriginRedirect())
    request = Request(url, method=method, headers={"User-Agent": "Laberinto-release-check/1.0"})
    with opener.open(request, timeout=60) as response:
        if response.status != 200:
            raise CheckError(f"HTTP {response.status}")
        return response.geturl(), response.headers, response.read()


def verify_page(base, url):
    final, headers, body = read(base, url)
    if final != url or "noindex" in headers.get("X-Robots-Tag", "").lower():
        raise CheckError("redirección o noindex inesperado")
    if not headers.get("Content-Security-Policy"):
        raise CheckError("falta política de contenido")
    page = PageMetadata()
    page.feed(body.decode("utf-8"))
    page.validate(url)
    if url == base:
        broken = [href for href in page.links if href.startswith("#") and len(href) > 1 and href[1:] not in page.ids]
        if broken:
            raise CheckError(f"enlaces internos sin destino: {broken}")


def verify_photo(base, url):
    final, headers, _ = read(base, url, "HEAD")
    if final != url or headers.get_content_type() != "image/webp":
        raise CheckError("la miniatura no responde como WebP")


def verify_robots(base, text, public_urls):
    parser = RobotFileParser()
    parser.parse(text.splitlines())
    if urljoin(base, "sitemap.xml") not in (parser.site_maps() or []):
        raise CheckError("robots.txt no enlaza al sitemap")
    private_paths = ("admin/", "admin-fotos/1/", "admin-fotos-del-sitio/1/", "admin-fotos-colecciones/1/")
    if any(parser.can_fetch("*", urljoin(base, path)) for path in private_paths):
        raise CheckError("robots.txt no excluye todas las rutas administrativas")
    if any(not parser.can_fetch("*", url) for url in public_urls):
        raise CheckError("robots.txt bloquea una ruta pública")


def batch_check(base, urls, checker):
    def checked(url):
        try:
            checker(base, url)
            return None
        except Exception as exc:
            return f"{url}: {exc}"
    with ThreadPoolExecutor(max_workers=3) as pool:
        return [error for error in pool.map(checked, urls) if error]


def check_site(base, check_photos=False):
    base = base.rstrip("/") + "/"
    parsed = urlsplit(base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password or parsed.path != "/" or parsed.query or parsed.fragment:
        raise CheckError("ingresá la URL base del sitio, sin credenciales ni rutas")
    _, _, health = read(base, "healthz/")
    if json.loads(health).get("status") != "ok":
        raise CheckError("healthz no devuelve ok")
    _, api_headers, api = read(base, "api/catalogo/")
    if "noindex" not in api_headers.get("X-Robots-Tag", "").lower():
        raise CheckError("API del catálogo sin noindex")
    products = json.loads(api)
    urls = [base] + [urljoin(base, product["url"]) for product in products]
    previews = [urljoin(base, photo["preview_url"]) for product in products for photo in product["fotos"]]
    _, _, sitemap = read(base, "sitemap.xml")
    listed = [node.text for node in ElementTree.fromstring(sitemap).findall(".//{*}loc")]
    if len(set(listed)) != len(listed) or set(listed) != set(urls):
        raise CheckError("el sitemap no coincide con los productos públicos")
    _, _, robots = read(base, "robots.txt")
    verify_robots(base, robots.decode("utf-8"), urls + previews)
    final_admin, _, login = read(base, "admin/")
    if urlsplit(final_admin).path != "/admin/login/" or b"csrfmiddlewaretoken" not in login:
        raise CheckError("el administrador no deriva al login protegido")
    errors = batch_check(base, urls, verify_page)
    if check_photos:
        errors.extend(batch_check(base, previews, verify_photo))
    if errors:
        raise CheckError("\n".join(errors))
    return {"productos": len(products), "variantes": sum(len(p["opciones"]) for p in products),
            "paginas": len(urls), "miniaturas_verificadas": len(previews) if check_photos else 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="https://el-laberinto-lvar.onrender.com/")
    parser.add_argument("--photos", action="store_true", help="Comprobar todas las miniaturas con HEAD")
    args = parser.parse_args()
    try:
        result = check_site(args.base_url, args.photos)
    except Exception as exc:
        parser.exit(1, f"Verificación fallida: {exc}\n")
    print("Sitio verificado:", json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
