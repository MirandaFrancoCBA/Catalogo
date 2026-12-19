import unittest

from check_public_site import CheckError, PageMetadata, verify_robots


BASE = "https://example.invalid/"


class ReleaseCheckTests(unittest.TestCase):
    def page(self, extra=""):
        parser = PageMetadata()
        parser.feed(f'<title>Maceta</title><meta name="description" content="Maceta artesanal">'
                    f'<link rel="canonical" href="{BASE}">'
                    '<script type="application/ld+json">{"@type":"ItemPage"}</script>' + extra)
        return parser

    def test_valid_metadata(self):
        self.page().validate(BASE)

    def test_rejects_wrong_canonical_and_noindex(self):
        with self.assertRaises(CheckError):
            self.page().validate(BASE + "producto/")
        with self.assertRaises(CheckError):
            self.page('<meta name="robots" content="NOINDEX">').validate(BASE)

    def test_robots_must_protect_private_previews_but_allow_public_ones(self):
        robots = f"Sitemap: {BASE}sitemap.xml\nUser-agent: *\nDisallow: /admin/\nDisallow: /admin-fotos/\nDisallow: /admin-fotos-del-sitio/\n"
        with self.assertRaises(CheckError):
            verify_robots(BASE, robots, [BASE])
        fixed = robots + "Disallow: /admin-fotos-colecciones/\n"
        verify_robots(BASE, fixed, [BASE, BASE+"fotos-colecciones/1/hash.webp"])
        with self.assertRaises(CheckError):
            verify_robots(BASE, fixed+"Disallow: /fotos-colecciones/\n", [BASE+"fotos-colecciones/1/hash.webp"])


if __name__ == "__main__":
    unittest.main()
