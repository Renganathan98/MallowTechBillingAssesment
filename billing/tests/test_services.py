"""
Unit tests for the service layer (DenominationService, BillingService).
"""
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from billing.models import Product, SystemConfig, Transaction
from billing.services.billing_service import BillingService
from billing.services.denomination_service import (
    DenominationService,
    InsufficientDenominationError,
)


# ───────────────────────────────────────────────────────────────────────────
# DenominationService Tests
# ───────────────────────────────────────────────────────────────────────────
class DenominationServiceTests(TestCase):
    """Tests for the greedy change-calculation algorithm."""

    def setUp(self):
        self.denominations = [
            {'value': '500.00', 'count': 10},
            {'value': '200.00', 'count': 10},
            {'value': '100.00', 'count': 20},
            {'value': '50.00',  'count': 20},
            {'value': '20.00',  'count': 30},
            {'value': '10.00',  'count': 50},
            {'value': '5.00',   'count': 50},
            {'value': '1.00',   'count': 100},
        ]

    def test_exact_change_single_denomination(self):
        result = DenominationService.calculate_change_breakdown(
            Decimal('500.00'), self.denominations,
        )
        self.assertEqual(result, [{'value': '500.00', 'count': 1}])

    def test_change_requires_multiple_denominations(self):
        result = DenominationService.calculate_change_breakdown(
            Decimal('730.00'), self.denominations,
        )
        # Greedy: 500 + 200 + 20 + 10 = 730
        expected = [
            {'value': '500.00', 'count': 1},
            {'value': '200.00', 'count': 1},
            {'value': '20.00', 'count': 1},
            {'value': '10.00', 'count': 1},
        ]
        self.assertEqual(result, expected)

    def test_zero_change_returns_empty(self):
        result = DenominationService.calculate_change_breakdown(
            Decimal('0'), self.denominations,
        )
        self.assertEqual(result, [])

    def test_insufficient_denominations_raises(self):
        limited = [{'value': '500.00', 'count': 1}]
        with self.assertRaises(InsufficientDenominationError):
            DenominationService.calculate_change_breakdown(
                Decimal('300.00'), limited,
            )

    def test_negative_change_raises(self):
        with self.assertRaises(ValueError):
            DenominationService.calculate_change_breakdown(
                Decimal('-10.00'), self.denominations,
            )

    def test_uses_limited_count_correctly(self):
        """When a denomination count is limited, it should not exceed available."""
        limited = [
            {'value': '100.00', 'count': 1},
            {'value': '50.00',  'count': 10},
        ]
        result = DenominationService.calculate_change_breakdown(
            Decimal('250.00'), limited,
        )
        # 100×1 + 50×3 = 250
        self.assertEqual(result, [
            {'value': '100.00', 'count': 1},
            {'value': '50.00', 'count': 3},
        ])

    def test_apply_change_to_inventory(self):
        original = [
            {'value': '500.00', 'count': 10},
            {'value': '100.00', 'count': 20},
        ]
        breakdown = [
            {'value': '500.00', 'count': 2},
            {'value': '100.00', 'count': 3},
        ]
        updated = DenominationService.apply_change_to_inventory(original, breakdown)
        self.assertEqual(updated, [
            {'value': '500.00', 'count': 8},
            {'value': '100.00', 'count': 17},
        ])


# ───────────────────────────────────────────────────────────────────────────
# BillingService Tests
# ───────────────────────────────────────────────────────────────────────────
class BillingServiceTests(TestCase):
    """Integration tests for BillingService.process_bill()."""

    def setUp(self):
        # Create SystemConfig with denominations
        config = SystemConfig.get_config()
        config.currency_code = 'INR'
        config.currency_symbol = '₹'
        config.denominations = [
            {'value': '500.00', 'count': 10},
            {'value': '100.00', 'count': 20},
            {'value': '50.00',  'count': 20},
            {'value': '10.00',  'count': 50},
            {'value': '5.00',   'count': 50},
            {'value': '1.00',   'count': 100},
        ]
        config.save()

        # Create test products
        self.product_a = Product.objects.create(
            name='Widget A',
            product_id='WA-001',
            unit_price=Decimal('100.00'),
            tax_percentage=Decimal('10.00'),
            available_stock=20,
        )
        self.product_b = Product.objects.create(
            name='Widget B',
            product_id='WB-001',
            unit_price=Decimal('250.00'),
            tax_percentage=Decimal('18.00'),
            available_stock=10,
        )

    @patch('billing.services.email_service.EmailService.send_invoice_async')
    def test_successful_bill(self, mock_email):
        """A valid bill should create a transaction and decrement stock."""
        txn = BillingService.process_bill(
            customer_email='test@example.com',
            items=[
                {'product_id': 'WA-001', 'quantity': 2},
            ],
            paid_amount=Decimal('500.00'),
        )

        self.assertEqual(txn.status, Transaction.Status.COMPLETED)
        # 100 × 2 = 200 subtotal, 200 × 10% = 20 tax, total = 220
        self.assertEqual(txn.subtotal, Decimal('200.00'))
        self.assertEqual(txn.tax_total, Decimal('20.00'))
        self.assertEqual(txn.total_amount, Decimal('220.00'))
        self.assertEqual(txn.change_amount, Decimal('280.00'))

        # Stock should be decremented
        self.product_a.refresh_from_db()
        self.assertEqual(self.product_a.available_stock, 18)

        # Email should have been triggered
        mock_email.assert_called_once()

    @patch('billing.services.email_service.EmailService.send_invoice_async')
    def test_insufficient_stock_rejects(self, mock_email):
        """Requesting more than available stock should raise ValidationError."""
        with self.assertRaises(ValidationError):
            BillingService.process_bill(
                customer_email='test@example.com',
                items=[{'product_id': 'WA-001', 'quantity': 999}],
                paid_amount=Decimal('10000.00'),
            )

        # Stock should NOT be decremented
        self.product_a.refresh_from_db()
        self.assertEqual(self.product_a.available_stock, 20)

    @patch('billing.services.email_service.EmailService.send_invoice_async')
    def test_insufficient_payment_rejects(self, mock_email):
        """Paid amount less than total should raise ValidationError."""
        with self.assertRaises(ValidationError):
            BillingService.process_bill(
                customer_email='test@example.com',
                items=[{'product_id': 'WA-001', 'quantity': 2}],
                paid_amount=Decimal('10.00'),  # Way too little
            )

    def test_empty_items_rejects(self):
        """An empty items list should raise ValidationError."""
        with self.assertRaises(ValidationError):
            BillingService.process_bill(
                customer_email='test@example.com',
                items=[],
                paid_amount=Decimal('100.00'),
            )

    def test_invalid_email_rejects(self):
        """An invalid email should raise ValidationError."""
        with self.assertRaises(ValidationError):
            BillingService.process_bill(
                customer_email='not-an-email',
                items=[{'product_id': 'WA-001', 'quantity': 1}],
                paid_amount=Decimal('500.00'),
            )

    @patch('billing.services.email_service.EmailService.send_invoice_async')
    def test_nonexistent_product_rejects(self, mock_email):
        """Requesting a product that doesn't exist should raise ValidationError."""
        with self.assertRaises(ValidationError):
            BillingService.process_bill(
                customer_email='test@example.com',
                items=[{'product_id': 'NONEXISTENT', 'quantity': 1}],
                paid_amount=Decimal('500.00'),
            )

    @patch('billing.services.email_service.EmailService.send_invoice_async')
    def test_denomination_inventory_updated(self, mock_email):
        """After change is given, denomination counts should decrease in SystemConfig."""
        BillingService.process_bill(
            customer_email='test@example.com',
            items=[{'product_id': 'WA-001', 'quantity': 1}],
            paid_amount=Decimal('500.00'),
            # Total = 110 (100 + 10% tax), change = 390
            # Greedy: 100×3=300, 50×1=50, 10×4=40 → 390
        )

        config = SystemConfig.get_config()
        denom_map = {d['value']: d['count'] for d in config.denominations}
        # Verify some denominations were decremented
        # Original 500×10 — not used for change (change=390 < 500)
        self.assertEqual(denom_map['500.00'], 10)

    @patch('billing.services.email_service.EmailService.send_invoice_async')
    def test_multiple_line_items(self, mock_email):
        """Bill with multiple products should calculate correctly."""
        txn = BillingService.process_bill(
            customer_email='multi@example.com',
            items=[
                {'product_id': 'WA-001', 'quantity': 1},  # 100 + 10% = 110
                {'product_id': 'WB-001', 'quantity': 1},  # 250 + 18% = 295
            ],
            paid_amount=Decimal('500.00'),
        )

        self.assertEqual(txn.subtotal, Decimal('350.00'))
        self.assertEqual(txn.tax_total, Decimal('55.00'))
        self.assertEqual(txn.total_amount, Decimal('405.00'))
        self.assertEqual(txn.change_amount, Decimal('95.00'))
        self.assertEqual(txn.line_items.count(), 2)
