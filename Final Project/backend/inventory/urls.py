from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("departments", views.DepartmentViewSet, basename="department")
router.register("categories", views.CategoryViewSet, basename="category")
router.register("items", views.ItemViewSet, basename="item")
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("prices", views.SupplierPriceViewSet, basename="price")
router.register("transactions", views.TransactionViewSet, basename="transaction")

urlpatterns = router.urls + [
    path("import/<str:kind>/", views.ImportView.as_view()),
    path("import/<str:kind>/template/", views.TemplateView.as_view()),
    path("export/<str:kind>/", views.ExportView.as_view()),
]
