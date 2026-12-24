from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.urls import include, path


def index(_request):
    page = settings.FRONTEND_DIST / "index.html"
    if page.exists():
        return FileResponse(page.open("rb"), content_type="text/html")
    return HttpResponse("Frontend not built. Run `npm run build` in frontend/.", status=404)


urlpatterns = [
    path("api/", include("planner.urls")),
    path("", index),
]
