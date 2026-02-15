import json

from django.contrib import admin
from django.utils.html import format_html

from .models import Product, SystemConfig, Transaction, TransactionLineItem


# ---------------------------------------------------------------------------
# SystemConfig — singleton admin
# ---------------------------------------------------------------------------
@admin.register(SystemConfig)
class SystemConfigAdmin(admin.ModelAdmin):
    """
    Admin for SystemConfig.

    Shows ``denominations`` as pretty-printed JSON in the change form.
    """

    list_display = ('currency_code', 'currency_symbol', 'denomination_summary', 'updated_at')
    readonly_fields = ('updated_at',)

    def denomination_summary(self, obj):
        if not obj.denominations:
            return '—'
        parts = [
            f'{d["value"]}×{d["count"]}'
            for d in obj.denominations[:6]
        ]
        suffix = '…' if len(obj.denominations) > 6 else ''
        return ', '.join(parts) + suffix

    denomination_summary.short_description = 'Denominations (preview)'


# ---------------------------------------------------------------------------
# Product
# ---------------------------------------------------------------------------
@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('product_id', 'name', 'unit_price', 'tax_percentage', 'available_stock', 'updated_at')
    search_fields = ('name', 'product_id')
    list_filter = ('tax_percentage',)
    list_editable = ('available_stock',)
    ordering = ('name',)


# ---------------------------------------------------------------------------
# Transaction + Line Items (inline)
# ---------------------------------------------------------------------------
class TransactionLineItemInline(admin.TabularInline):
    model = TransactionLineItem
    extra = 0
    readonly_fields = (
        'product', 'product_name', 'product_id_snapshot',
        'quantity', 'unit_price', 'tax_percentage',
        'line_subtotal', 'line_tax', 'line_total',
    )

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        'short_id', 'customer_email', 'total_amount',
        'paid_amount', 'change_amount', 'status', 'created_at',
    )
    list_filter = ('status', 'created_at')
    search_fields = ('customer_email', 'id')
    readonly_fields = (
        'id', 'customer_email', 'subtotal', 'tax_total',
        'total_amount', 'paid_amount', 'change_amount',
        'denomination_breakdown', 'status', 'created_at',
    )
    inlines = [TransactionLineItemInline]
    ordering = ('-created_at',)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def short_id(self, obj):
        return str(obj.id)[:8] + '…'

    short_id.short_description = 'Transaction ID'
