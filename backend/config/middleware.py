"""Browser security headers for the storefront and administrative site."""

# The storefront serves its own scripts, styles, images and APIs. JSON-LD and
# the initial catalog JSON are inert data, not executable inline scripts.
PUBLIC_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=()"


class BrowserSecurityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        # Django admin has its own scripts and widgets (including photo
        # previews). Do not apply an untested storefront policy to the admin.
        match = request.resolver_match
        if (
            match is not None
            and match.view_name in {"home", "product-detail"}
            and response.headers.get("Content-Type", "").startswith("text/html")
        ):
            response.headers.setdefault("Content-Security-Policy", PUBLIC_CONTENT_SECURITY_POLICY)
        return response
