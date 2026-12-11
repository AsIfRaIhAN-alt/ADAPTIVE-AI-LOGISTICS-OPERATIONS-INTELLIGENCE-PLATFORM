from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/", views.DashboardView.as_view()),
    path("forecast/", views.ForecastView.as_view()),
    path("recommendations/", views.RecommendationView.as_view()),
    path("recommendations/suppliers/<int:item_id>/", views.SupplierComparisonView.as_view()),
    path("decisions/", views.DecisionView.as_view()),
    path("memory/", views.MemoryView.as_view()),
    path("alerts/", views.AlertsView.as_view()),
    path("anomalies/", views.AnomalyView.as_view()),
    path("rfm/", views.RFMView.as_view()),
    path("finance/", views.FinanceView.as_view()),
    path("models/", views.ModelView.as_view()),
    path("whatif/", views.WhatIfView.as_view()),
    path("profit/", views.ProfitView.as_view()),
    path("pricing/", views.PriceAdvisorView.as_view()),
    path("cashflow/", views.CashFlowView.as_view()),
    path("finance/settings/", views.FinanceSettingsView.as_view()),
    path("accuracy/", views.AccuracyView.as_view()),
    path("market/", views.MarketView.as_view()),
    path("market/settings/", views.MarketSettingsView.as_view()),
    path("market/run/", views.MarketRunView.as_view()),
    path("market/<int:item_id>/", views.MarketItemView.as_view()),
    path("purchase-orders/", views.PurchaseOrderListView.as_view()),
    path("purchase-orders/<int:pk>/", views.PurchaseOrderDetailView.as_view()),
    path("purchase-orders/<int:pk>/send/", views.PurchaseOrderSendView.as_view()),
    path("purchase-orders/<int:pk>/receive/", views.PurchaseOrderReceiveView.as_view()),
]
