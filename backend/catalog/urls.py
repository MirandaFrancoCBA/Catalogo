from django.urls import path
from . import views

urlpatterns = [
    path("", views.public_home, name="home"),
    path("healthz/", views.health, name="health"),
    path("api/catalogo/", views.public_catalog, name="public-catalog"),
    path("api/fotos-del-sitio/", views.public_site_images, name="public-site-images"),
    path("fotos/<int:pk>/<str:digest>/mini-v1.webp", views.public_preview, name="product-preview"),
    path("fotos/<int:pk>/<str:digest>.webp", views.public_photo, name="product-photo"),
    path("fotos-del-sitio/<int:pk>/<str:digest>.webp", views.public_site_photo, name="site-photo"),
    path("admin-fotos/<int:pk>/", views.admin_photo, name="admin-photo"),
    path("admin-fotos-del-sitio/<int:pk>/", views.admin_site_photo, name="admin-site-photo"),
    path("img/<path:filename>", views.original_photo, name="original-photo"),
    path("<str:filename>", views.frontend_asset, name="frontend-asset"),
]
