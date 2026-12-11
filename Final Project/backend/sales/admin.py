from django.contrib import admin

from .models import Customer, Expense, Invoice, InvoiceLine


class LineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("number", "date", "customer", "total", "paid_amount")
    inlines = [LineInline]


admin.site.register(Customer)
admin.site.register(Expense)
