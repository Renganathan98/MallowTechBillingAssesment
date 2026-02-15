import json
import logging

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from billing.forms import BillingForm
from billing.models import Product, SystemConfig, Transaction
from billing.services.billing_service import BillingService

logger = logging.getLogger('billing.views')


class BillingPageView(View):
    """The main billing interface."""

    def get(self, request):
        config = SystemConfig.get_config()
        products = Product.objects.filter(available_stock__gt=0)
        form = BillingForm()

        # Pre-serialise product catalogue for the JavaScript dynamic rows
        products_json = json.dumps([
            {
                'product_id': p.product_id,
                'name': p.name,
                'unit_price': str(p.unit_price),
                'tax_percentage': str(p.tax_percentage),
                'available_stock': p.available_stock,
            }
            for p in products
        ])

        return render(request, 'billing/billing_page.html', {
            'form': form,
            'config': config,
            'products': products,
            'products_json': products_json,
        })

    def post(self, request):
        config = SystemConfig.get_config()
        products = Product.objects.filter(available_stock__gt=0)
        form = BillingForm(request.POST)

        products_json = json.dumps([
            {
                'product_id': p.product_id,
                'name': p.name,
                'unit_price': str(p.unit_price),
                'tax_percentage': str(p.tax_percentage),
                'available_stock': p.available_stock,
            }
            for p in products
        ])

        if not form.is_valid():
            return render(request, 'billing/billing_page.html', {
                'form': form,
                'config': config,
                'products': products,
                'products_json': products_json,
            })

        customer_email = form.cleaned_data['customer_email']
        paid_amount = form.cleaned_data['paid_amount']

        # ── Parse dynamic product rows ──
        product_ids = request.POST.getlist('product_id')
        quantities = request.POST.getlist('quantity')

        items = []
        for pid, qty_str in zip(product_ids, quantities):
            pid = pid.strip()
            if not pid:
                continue
            try:
                qty = int(qty_str)
            except (ValueError, TypeError):
                messages.error(request, f'Invalid quantity for product "{pid}".')
                return render(request, 'billing/billing_page.html', {
                    'form': form,
                    'config': config,
                    'products': products,
                    'products_json': products_json,
                })
            if qty <= 0:
                continue
            items.append({'product_id': pid, 'quantity': qty})

        if not items:
            messages.error(request, 'Please add at least one product.')
            return render(request, 'billing/billing_page.html', {
                'form': form,
                'config': config,
                'products': products,
                'products_json': products_json,
            })

        # ── Reject duplicate product selections ──
        seen_pids = set()
        for item in items:
            if item['product_id'] in seen_pids:
                messages.error(
                    request,
                    f'Product "{item["product_id"]}" is selected more than once. '
                    'Please remove duplicate entries.'
                )
                return render(request, 'billing/billing_page.html', {
                    'form': form,
                    'config': config,
                    'products': products,
                    'products_json': products_json,
                })
            seen_pids.add(item['product_id'])

        # ── Parse denomination override (from Billing Summary inputs) ──
        denomination_counts = []
        for denom in config.denominations:
            val = str(denom['value'])
            field_name = f'denom_{val}'
            count_str = request.POST.get(field_name, str(denom.get('count', 0)))
            try:
                count = int(count_str)
            except (ValueError, TypeError):
                count = int(denom.get('count', 0))
            denomination_counts.append({'value': val, 'count': count})

        # ── Delegate to service ──
        try:
            txn = BillingService.process_bill(
                customer_email=customer_email,
                items=items,
                paid_amount=paid_amount,
                denomination_counts=denomination_counts if denomination_counts else None,
            )
            messages.success(request, 'Bill generated successfully!')
            return redirect('billing:bill_summary', transaction_id=txn.id)

        except ValidationError as exc:
            logger.warning(
                'bill_attempt_failed',
                extra={
                    'event': 'bill_attempt_failed',
                    'customer_email': customer_email,
                    'error': str(exc),
                },
            )
            error_msg = exc.message if hasattr(exc, 'message') else str(exc)
            messages.error(request, error_msg)
            return render(request, 'billing/billing_page.html', {
                'form': form,
                'config': config,
                'products': products,
                'products_json': products_json,
            })


class BillSummaryView(View):
    """Displays the full breakdown of a completed transaction."""

    def get(self, request, transaction_id):
        txn = get_object_or_404(
            Transaction.objects.prefetch_related('line_items__product'),
            pk=transaction_id,
        )
        config = SystemConfig.get_config()
        return render(request, 'billing/billing_summary.html', {
            'transaction': txn,
            'line_items': txn.line_items.all(),
            'config': config,
        })
