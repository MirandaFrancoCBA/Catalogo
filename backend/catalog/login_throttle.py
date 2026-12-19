"""Database-backed throttling for the public admin login form."""
from datetime import timedelta
from ipaddress import ip_address, ip_network
from math import ceil

from django.conf import settings
from django.db import transaction
from django.shortcuts import render
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import salted_hmac

from .models import AdminLoginWindow


def client_key(request):
    """Use the Render-overwritten Cloudflare header only on the Render host."""
    candidates = []
    if settings.ADMIN_LOGIN_TRUST_RENDER_PROXY:
        candidates.append(request.META.get("HTTP_CF_CONNECTING_IP", ""))
    candidates.append(request.META.get("REMOTE_ADDR", ""))
    identity = "unknown"
    for candidate in candidates:
        try:
            address = ip_address(candidate)
        except ValueError:
            continue
        if address.version == 6 and address.ipv4_mapped:
            address = address.ipv4_mapped
        # Treat IPv6 privacy-address rotation within a /64 as the same source.
        identity = str(ip_network(f"{address}/64", strict=False)) if address.version == 6 else str(address)
        break
    return salted_hmac("catalog.admin.login.v1", identity, algorithm="sha256").hexdigest()


def reserve_attempt(key):
    """Reserve one attempt before authentication. Return seconds until retry, or 0."""
    # Purge expired counters on login activity; neither raw IPs nor credentials
    # are stored. The indexed expiration filter is intentionally outside the lock.
    AdminLoginWindow.objects.filter(expires_at__lte=timezone.now()).delete()
    with transaction.atomic():
        now = timezone.now()
        window, _ = AdminLoginWindow.objects.select_for_update().get_or_create(
            key=key,
            defaults={"expires_at": now + timedelta(seconds=settings.ADMIN_LOGIN_WINDOW_SECONDS)},
        )
        now = timezone.now()
        if window.expires_at <= now:
            window.attempts = 0
            window.expires_at = now + timedelta(seconds=settings.ADMIN_LOGIN_WINDOW_SECONDS)
        if window.attempts >= settings.ADMIN_LOGIN_LIMIT:
            return max(1, ceil((window.expires_at - now).total_seconds()))
        window.attempts += 1
        window.save(update_fields=["attempts", "expires_at"])
    return 0


class AdminLoginThrottleMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        match = request.resolver_match
        # CsrfViewMiddleware runs before this hook. Only submission to the
        # anonymous admin sign-in counts, never public traffic or staff edits.
        if request.method != "POST" or match is None or match.view_name != "admin:login":
            return None
        if request.user.is_authenticated and request.user.is_staff and request.user.is_active:
            return None
        retry = reserve_attempt(client_key(request))
        if not retry:
            return None
        response = render(request, "admin/login_throttled.html", {"minutes": ceil(retry / 60)}, status=429)
        response["Retry-After"] = str(retry)
        add_never_cache_headers(response)
        return response
