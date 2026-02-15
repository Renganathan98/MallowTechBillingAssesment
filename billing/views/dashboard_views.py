from django.shortcuts import render
from django.views import View

from billing.models import Product, Transaction

class DashboardView(View):
    """Landing page with navigation links."""

    def get(self, request):
        product_count = Product.objects.count()
        transaction_count = Transaction.objects.count()
        return render(request, 'billing/dashboard.html', {
            'product_count': product_count,
            'transaction_count': transaction_count,
        })
