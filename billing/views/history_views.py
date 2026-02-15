from django.shortcuts import redirect, render
from django.views import View

from billing.forms import PurchaseHistorySearchForm
from billing.models import SystemConfig, Transaction

class PurchaseHistorySearchView(View):
    """Search form to look up purchases by customer email."""

    def get(self, request):
        form = PurchaseHistorySearchForm()
        return render(request, 'billing/purchase_history_search.html', {
            'form': form,
        })

    def post(self, request):
        form = PurchaseHistorySearchForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            return redirect('billing:purchase_history', email=email)
        return render(request, 'billing/purchase_history_search.html', {
            'form': form,
        })


class PurchaseHistoryView(View):
    """List all transactions for a given customer email."""

    def get(self, request, email):
        transactions = (
            Transaction.objects
            .filter(customer_email=email)
            .prefetch_related('line_items')
            .order_by('-created_at')
        )
        config = SystemConfig.get_config()
        return render(request, 'billing/purchase_history.html', {
            'transactions': transactions,
            'customer_email': email,
            'config': config,
        })
