from django.contrib.auth.views import LogoutView
from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.user_login_view, name="login"),
    path("admin-login/", views.admin_login_view, name="admin_login"),
    path("logout/", LogoutView.as_view(next_page="home"), name="logout"),
    path("register/", views.register_user, name="register"),
    path("user-dashboard/", views.user_dashboard, name="user_dashboard"),
    path("admin-dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("admin-dashboard/export-csv/", views.export_report_csv, name="export_report_csv"),
    path("equipment/", views.equipment_list, name="equipment_list"),
    path("materials/", views.material_list, name="material_list"),
    path("matching/", views.matching_view, name="matching"),
    path("requests/", views.requests_tracker, name="requests_tracker"),
    path("watchlist/<str:category>/<str:item_id>/", views.toggle_watchlist, name="toggle_watchlist"),
]