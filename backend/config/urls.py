from django.urls import path

from trips import views

urlpatterns = [
    path("api/health", views.health),
    path("api/geocode", views.geocode),
    path("api/routes", views.routes),
    path("api/plan", views.plan),
]
