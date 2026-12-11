from django.urls import path

from . import views

urlpatterns = [
    path("register/", views.RegisterView.as_view()),
    path("login/", views.LoginView.as_view()),
    path("logout/", views.LogoutView.as_view()),
    path("me/", views.MeView.as_view()),
    path("password/", views.ChangePasswordView.as_view()),
    path("roles/", views.RolesView.as_view()),
    path("organization/", views.OrganizationView.as_view()),
    path("members/", views.MembersView.as_view()),
    path("members/<int:pk>/", views.MemberDetailView.as_view()),
]
