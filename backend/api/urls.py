from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.HealthView.as_view()),
    path("places/", views.PlaceSearchView.as_view()),
    path("trips/", views.TripView.as_view()),
    path("heatmap/", views.HeatmapView.as_view()),
]
