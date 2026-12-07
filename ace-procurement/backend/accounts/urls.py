from django.urls import path

from . import views

urlpatterns = [
    path("register/", views.RegisterView.as_view()),
    path("login/", views.LoginView.as_view()),
    path("logout/", views.LogoutView.as_view()),
    path("me/", views.MeView.as_view()),
    path("users/", views.UserListCreateView.as_view()),
    path("users/<int:user_id>/", views.UserRoleUpdateView.as_view()),
    path("roles/permissions/", views.RolePermissionsView.as_view()),
    path("organization/preferences/", views.OrganizationPreferencesView.as_view()),
]
