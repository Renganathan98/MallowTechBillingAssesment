"""
Forms for the Billing application.

Only server-side validation — never trust client input.
"""
from decimal import Decimal, InvalidOperation

from django import forms
from django.core.exceptions import ValidationError

from .models import Product


class ProductForm(forms.ModelForm):
    """Form for creating / updating a Product."""

    class Meta:
        model = Product
        fields = ['name', 'product_id', 'unit_price', 'tax_percentage', 'available_stock']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'w-full rounded-lg border-gray-300 bg-gray-50 px-4 py-2.5 text-sm focus:border-indigo-500 focus:ring-indigo-500',
                'placeholder': 'Product name',
            }),
            'product_id': forms.TextInput(attrs={
                'class': 'w-full rounded-lg border-gray-300 bg-gray-50 px-4 py-2.5 text-sm focus:border-indigo-500 focus:ring-indigo-500',
                'placeholder': 'e.g. PROD-001',
            }),
            'unit_price': forms.NumberInput(attrs={
                'class': 'w-full rounded-lg border-gray-300 bg-gray-50 px-4 py-2.5 text-sm focus:border-indigo-500 focus:ring-indigo-500',
                'step': '0.01',
                'min': '0',
            }),
            'tax_percentage': forms.NumberInput(attrs={
                'class': 'w-full rounded-lg border-gray-300 bg-gray-50 px-4 py-2.5 text-sm focus:border-indigo-500 focus:ring-indigo-500',
                'step': '0.01',
                'min': '0',
            }),
            'available_stock': forms.NumberInput(attrs={
                'class': 'w-full rounded-lg border-gray-300 bg-gray-50 px-4 py-2.5 text-sm focus:border-indigo-500 focus:ring-indigo-500',
                'min': '0',
            }),
        }


class BillingForm(forms.Form):
    """
    Validates the *non-dynamic* fields of the Billing Summary.

    Product rows are validated in the service layer because their count
    is dynamic (managed by JavaScript on the client).
    """

    customer_email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'w-full rounded-lg border-gray-300 bg-gray-50 px-4 py-2.5 text-sm focus:border-indigo-500 focus:ring-indigo-500',
            'placeholder': 'customer@example.com',
        }),
    )
    paid_amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'w-full rounded-lg border-gray-300 bg-gray-50 px-4 py-2.5 text-sm focus:border-indigo-500 focus:ring-indigo-500',
            'step': '0.01',
            'min': '0.01',
            'placeholder': '0.00',
        }),
    )

    def clean_paid_amount(self):
        value = self.cleaned_data.get('paid_amount')
        if value is not None and value <= 0:
            raise ValidationError('Paid amount must be greater than zero.')
        return value


class PurchaseHistorySearchForm(forms.Form):
    """Simple search by customer email."""

    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'w-full rounded-lg border-gray-300 bg-gray-50 px-4 py-2.5 text-sm focus:border-indigo-500 focus:ring-indigo-500',
            'placeholder': 'Search by customer email…',
        }),
    )
