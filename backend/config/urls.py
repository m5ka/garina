from django.conf import settings
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import path
from django_otp.admin import OTPAdminSite

from .api import api

# The Django admin also requires the second factor (unless turned off for local development).
if settings.GARINA_REQUIRE_2FA:
    admin.site.__class__ = OTPAdminSite

urlpatterns = [path("api/", api.urls)]
if settings.GARINA_ENABLE_ADMIN:
    urlpatterns.append(path("admin/", admin.site.urls))

if settings.GARINA_FRONTEND_URL:
    # In development the app is served by Vite, not Django: send stray visits there.
    def to_frontend(request):
        return HttpResponseRedirect(settings.GARINA_FRONTEND_URL.rstrip("/") + "/")

    urlpatterns.append(path("", to_frontend))
