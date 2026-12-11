from django.contrib import admin

from .models import Category, Department, Item, Supplier, SupplierPrice, Transaction

for model in (Category, Department, Item, Supplier, SupplierPrice, Transaction):
    admin.site.register(model)
