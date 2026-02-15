"""
Billing Service — orchestrates the entire billing transaction.

All business rules live here, not in views or models.

Transaction flow
────────────────
1.  Validate inputs (email, items, paid amount).
2.  Lock products with ``select_for_update`` to prevent concurrent overselling.
3.  Calculate line-item totals (subtotal + tax per line, rounded to 2dp).
4.  Sum to transaction totals.
5.  Validate paid amount ≥ total.
6.  Calculate change.
7.  Lock SystemConfig and compute denomination breakdown (greedy).
8.  Update denomination inventory in SystemConfig.
9.  Decrement product stock.
10. Persist Transaction + TransactionLineItems.
11. Fire async invoice email.
12. Return the committed Transaction.

The entire flow runs inside ``@transaction.atomic`` with
``select_for_update`` on both products and SystemConfig to prevent
race conditions.
"""
import logging
import time
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction

from billing.models import Product, SystemConfig, Transaction, TransactionLineItem
from billing.services.denomination_service import (
    DenominationService,
    InsufficientDenominationError,
)
from billing.services.email_service import EmailService

logger = logging.getLogger('billing.services.billing')


class BillingService:
    """
    Stateless service class that processes billing transactions.
    """

    @staticmethod
    @transaction.atomic
    def process_bill(
        customer_email: str,
        items: list[dict[str, Any]],
        paid_amount: Decimal,
        denomination_counts: list[dict[str, Any]] | None = None,
    ) -> Transaction:
        """
        Process a full billing transaction atomically.

        Parameters
        ----------
        customer_email : str
            Valid email address for the customer.
        items : list[dict]
            Each dict must have ``product_id`` (str) and ``quantity`` (int).
        paid_amount : Decimal
            Amount the customer has paid.
        denomination_counts : list[dict] | None
            Optional override of current register denomination counts.
            Each dict has ``value`` (str) and ``count`` (int).
            If None, the current SystemConfig denominations are used.

        Returns
        -------
        Transaction
            The persisted, committed transaction.

        Raises
        ------
        ValidationError
            On any validation failure (bad email, insufficient stock,
            insufficient payment, denomination shortfall, etc.).
        """
        start_time = time.monotonic()

        # ------------------------------------------------------------------
        # 1. Input validation
        # ------------------------------------------------------------------
        BillingService._validate_email(customer_email)
        BillingService._validate_items(items)
        BillingService._validate_paid_amount(paid_amount)

        # ------------------------------------------------------------------
        # 2. Lock products (select_for_update) and validate stock
        # ------------------------------------------------------------------
        product_ids = [item['product_id'] for item in items]
        products_qs = (
            Product.objects
            .filter(product_id__in=product_ids)
            .select_for_update()
        )

        products_by_pid: dict[str, Product] = {
            p.product_id: p for p in products_qs
        }

        # Verify every requested product exists
        for item in items:
            if item['product_id'] not in products_by_pid:
                logger.warning(
                    'product_not_found',
                    extra={
                        'event': 'product_not_found',
                        'product_id': item['product_id'],
                    },
                )
                raise ValidationError(
                    f'Product "{item["product_id"]}" does not exist.'
                )

        # ------------------------------------------------------------------
        # 3. Calculate per-line totals
        # ------------------------------------------------------------------
        line_data: list[dict[str, Any]] = []
        subtotal = Decimal('0')
        tax_total = Decimal('0')

        for item in items:
            product = products_by_pid[item['product_id']]
            qty = int(item['quantity'])

            # Stock check
            if qty > product.available_stock:
                logger.warning(
                    'stock_validation_failure',
                    extra={
                        'event': 'stock_validation_failure',
                        'product_id': product.product_id,
                        'requested': qty,
                        'available': product.available_stock,
                    },
                )
                raise ValidationError(
                    f'Insufficient stock for "{product.name}". '
                    f'Requested {qty}, available {product.available_stock}.'
                )

            line_subtotal = (product.unit_price * qty).quantize(
                Decimal('0.01'), rounding=ROUND_HALF_UP
            )
            line_tax = (
                line_subtotal * product.tax_percentage / Decimal('100')
            ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            line_total = line_subtotal + line_tax

            line_data.append({
                'product': product,
                'quantity': qty,
                'unit_price': product.unit_price,
                'tax_percentage': product.tax_percentage,
                'line_subtotal': line_subtotal,
                'line_tax': line_tax,
                'line_total': line_total,
            })

            subtotal += line_subtotal
            tax_total += line_tax

        total_amount = subtotal + tax_total

        # ------------------------------------------------------------------
        # 4. Validate paid amount
        # ------------------------------------------------------------------
        if paid_amount < total_amount:
            logger.warning(
                'insufficient_payment',
                extra={
                    'event': 'insufficient_payment',
                    'total_amount': str(total_amount),
                    'paid_amount': str(paid_amount),
                },
            )
            raise ValidationError(
                f'Paid amount ({paid_amount}) is less than '
                f'total ({total_amount}).'
            )

        change_amount = (paid_amount - total_amount).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        )

        # ------------------------------------------------------------------
        # 5. Lock SystemConfig and compute denomination breakdown
        # ------------------------------------------------------------------
        config = (
            SystemConfig.objects
            .select_for_update()
            .get(pk=1)
        )

        # Use override counts if provided, otherwise use stored counts
        current_denoms = denomination_counts if denomination_counts else config.denominations

        denomination_breakdown: list[dict[str, Any]] = []
        if change_amount > Decimal('0'):
            try:
                denomination_breakdown = (
                    DenominationService.calculate_change_breakdown(
                        change_amount, current_denoms,
                    )
                )
            except InsufficientDenominationError as exc:
                logger.warning(
                    'denomination_failure',
                    extra={
                        'event': 'denomination_failure',
                        'change_amount': str(change_amount),
                        'error': str(exc),
                    },
                )
                raise ValidationError(str(exc)) from exc

            # Update denomination inventory in SystemConfig
            config.denominations = DenominationService.apply_change_to_inventory(
                current_denoms, denomination_breakdown,
            )
            config.save()

        # ------------------------------------------------------------------
        # 6. Decrement product stock
        # ------------------------------------------------------------------
        for ld in line_data:
            product = ld['product']
            product.available_stock -= ld['quantity']
            product.save(update_fields=['available_stock', 'updated_at'])

        # ------------------------------------------------------------------
        # 7. Persist transaction
        # ------------------------------------------------------------------
        # Build a full breakdown showing ALL denominations (0 for unused)
        # so the cashier sees the complete picture: e.g. 500:0, 100:4
        used_map = {
            str(b['value']): b['count'] for b in denomination_breakdown
        }
        # Use current_denoms (sorted high→low) to preserve order
        breakdown_dict = {}
        for denom in current_denoms:
            val = str(denom['value'])
            breakdown_dict[val] = used_map.get(val, 0)

        txn = Transaction.objects.create(
            customer_email=customer_email,
            subtotal=subtotal,
            tax_total=tax_total,
            total_amount=total_amount,
            paid_amount=paid_amount,
            change_amount=change_amount,
            denomination_breakdown=breakdown_dict,
            status=Transaction.Status.COMPLETED,
        )

        line_item_objects = [
            TransactionLineItem(
                transaction=txn,
                product=ld['product'],
                product_name=ld['product'].name,
                product_id_snapshot=ld['product'].product_id,
                quantity=ld['quantity'],
                unit_price=ld['unit_price'],
                tax_percentage=ld['tax_percentage'],
                line_subtotal=ld['line_subtotal'],
                line_tax=ld['line_tax'],
                line_total=ld['line_total'],
            )
            for ld in line_data
        ]
        TransactionLineItem.objects.bulk_create(line_item_objects)

        # ------------------------------------------------------------------
        # 8. Async invoice email (non-blocking)
        # ------------------------------------------------------------------
        # Refetch to include line_items for the email template
        txn = (
            Transaction.objects
            .prefetch_related('line_items')
            .get(pk=txn.pk)
        )
        EmailService.send_invoice_async(txn)

        # ------------------------------------------------------------------
        # 9. Metrics logging
        # ------------------------------------------------------------------
        elapsed_ms = (time.monotonic() - start_time) * 1000
        logger.info(
            'bill_generated',
            extra={
                'event': 'bill_generated',
                'transaction_id': str(txn.id),
                'customer_email': customer_email,
                'total_amount': str(total_amount),
                'change_amount': str(change_amount),
                'line_item_count': len(line_data),
                'processing_time_ms': round(elapsed_ms, 2),
            },
        )

        return txn

    # ------------------------------------------------------------------
    # Private validation helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_email(email: str) -> None:
        if not email or not email.strip():
            raise ValidationError('Customer email is required.')
        try:
            validate_email(email)
        except ValidationError:
            raise ValidationError(f'"{email}" is not a valid email address.')

    @staticmethod
    def _validate_items(items: list[dict[str, Any]]) -> None:
        if not items:
            raise ValidationError('At least one product must be added to the bill.')
        for item in items:
            if not item.get('product_id'):
                raise ValidationError('Each item must have a product_id.')
            qty = item.get('quantity', 0)
            if not isinstance(qty, int) or qty <= 0:
                raise ValidationError(
                    f'Quantity for product "{item.get("product_id")}" '
                    f'must be a positive integer.'
                )

    @staticmethod
    def _validate_paid_amount(amount: Decimal) -> None:
        if amount is None or amount <= 0:
            raise ValidationError('Paid amount must be a positive number.')
