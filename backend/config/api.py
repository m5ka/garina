from django.conf import settings
from ninja import NinjaAPI

from accounts.api import router as auth_router
from dictionary.api import router as dictionary_router
from dictionary.services import ValidationFailed
from library.api import router as library_router
from wiki.api import section_router
from wiki.models import Section

api = NinjaAPI(
    title="Oderian dictionary", version="1.0", urls_namespace="api",
    # interactive docs only in development (they load Swagger UI from a CDN)
    docs_url="/docs" if settings.GARINA_API_DOCS else None,
    openapi_url="/openapi.json" if settings.GARINA_API_DOCS else None,
)
api.add_router("/auth", auth_router)
for section in Section:  # /wiki, /culture
    api.add_router(f"/{section.value}", section_router(section))
api.add_router("/", library_router)
api.add_router("/", dictionary_router)


@api.exception_handler(ValidationFailed)
def validation_failed(request, exc):
    return api.create_response(request, {"detail": str(exc), "code": exc.code}, status=exc.status)
