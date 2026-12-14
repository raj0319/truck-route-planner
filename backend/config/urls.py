from django.conf import settings
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("api/", include("routing.urls")),
]

# In production Django also serves the built React app.
if (settings.FRONTEND_DIST / "index.html").exists():
    urlpatterns.append(path("", TemplateView.as_view(template_name="index.html")))
