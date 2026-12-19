"""Render owner-edited content into the shared public HTML with safe escaping.

The marked original content remains usable on GitHub Pages without Django.
Only trusted markup is generated here; all database text is treated as plain text.
"""
import json
import re
from urllib.parse import quote

from django.db.models import Q
from django.utils import timezone
from django.utils.html import escape, format_html, format_html_join

from .models import Notice, SiteContent


CONTENT_MARKER = re.compile(r"<!--site:(\w+)-->.*?<!--/site:\1-->", re.DOTALL)
LINK_MARKER = re.compile(r'data-site-link="(\w+)" href="[^"]*"')
STRUCTURED_DATA = re.compile(r'(<script type="application/ld\+json">)(.*?)(</script>)', re.DOTALL)


def visible_notices():
    today = timezone.localdate()
    return Notice.objects.filter(is_published=True).filter(
        Q(start_date__isnull=True) | Q(start_date__lte=today),
        Q(end_date__isnull=True) | Q(end_date__gte=today),
    )


def display_phone(number):
    return {"5493541527600": "3541 527600", "5493804682803": "3804 682803"}.get(number, "+" + number)


def render_site_content(html):
    content = SiteContent.objects.filter(pk=1).first() or SiteContent()
    whatsapp_url = f"https://wa.me/{content.whatsapp}"
    links = {
        "whatsapp": whatsapp_url,
        "wholesale_whatsapp": whatsapp_url + "?text=" + quote("Hola El Laberinto, quisiera consultar por precios y condiciones mayoristas."),
        "maps": content.maps_url,
        "instagram": content.instagram_url,
        "facebook": content.facebook_url,
    }
    html = LINK_MARKER.sub(
        lambda match: format_html('data-site-link="{}" href="{}"', match[1], links[match[1]]),
        html,
    )

    def update_structured_data(match):
        data = json.loads(match[2])
        data.update(
            telephone="+" + content.whatsapp, email=content.email, hasMap=content.maps_url,
            sameAs=[content.instagram_url, content.facebook_url],
        )
        # JSON in a script element must not contain unexpected closing tags.
        payload = json.dumps(data, ensure_ascii=False).replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
        return match[1] + payload + match[3]

    html = STRUCTURED_DATA.sub(update_structured_data, html)
    title = format_html("{} <em>{}</em>", content.hero_title, content.hero_emphasis) if content.hero_emphasis else escape(content.hero_title)
    phones = [content.whatsapp] + ([content.secondary_phone] if content.secondary_phone else [])
    phone_links = format_html_join(" · ", '<a href="tel:+{}">{}</a>', ((n, display_phone(n)) for n in phones))
    notices = list(visible_notices())
    notice_markup = ""
    if notices:
        cards = format_html_join("", '<article class="notice-card"><h3>{}</h3><p>{}</p></article>', ((notice.title, notice.body) for notice in notices))
        notice_markup = format_html('<section class="site-notices container" aria-labelledby="notices-title"><h2 id="notices-title">Novedades y promociones</h2><div class="notice-grid">{}</div></section>', cards)
    hours = format_html('<div><dt>Horarios de atención</dt><dd class="opening-hours">{}</dd></div>', content.opening_hours) if content.opening_hours else ""
    fields = ("announcement", "hero_description", "catalog_title", "catalog_description",
              "wholesale_title", "wholesale_description", "visit_title", "visit_description")
    markup = {field: escape(getattr(content, field)) for field in fields}
    markup.update(
        hero_title=title,
        wholesale_minimum_meta=format_html('<meta name="wholesale-minimum" content="{}">', content.wholesale_minimum),
        wholesale_minimum_text=escape(f"Compra mínima mayorista: $ {content.wholesale_minimum:,}".replace(",", ".") + " (total con descuento aplicado)."),
        whatsapp_meta=format_html('<meta name="site-whatsapp" content="{}">', content.whatsapp),
        location_text=format_html("<dd>{}</dd>", content.location_text),
        phone_numbers=format_html("<dd>{}</dd>", phone_links),
        email_link=format_html('<a href="mailto:{}">{}</a>', quote(content.email, safe="@"), content.email),
        opening_hours=hours,
        notices=notice_markup,
    )
    return CONTENT_MARKER.sub(lambda match: str(markup[match[1]]), html)
