from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("api/meta/", views.meta, name="meta"),
    path("api/students/", views.students, name="students"),
    path("api/series/", views.series, name="series"),
]
