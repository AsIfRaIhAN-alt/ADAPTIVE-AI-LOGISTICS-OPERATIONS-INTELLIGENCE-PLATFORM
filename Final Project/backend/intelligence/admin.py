from django.contrib import admin

from .models import AlertDismissal, Decision, ForecastSnapshot, ItemMemory, PurchaseOrder, Recommendation

for model in (AlertDismissal, Decision, ForecastSnapshot, ItemMemory, PurchaseOrder, Recommendation):
    admin.site.register(model)
