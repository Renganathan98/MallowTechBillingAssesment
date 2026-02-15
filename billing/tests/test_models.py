"""
Unit tests for the Billing models.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from billing.models import Product, SystemConfig, Transaction, TransactionLineItem


class SystemConfigModelTests(TestCase):
    """Tests for the SystemConfig singleton model."""

    def test_get_config_creates_singleton(self):
        """get_config() should create and return a singleton row."""
        config = SystemConfig.get_config()
        self.assertEqual(config.pk, 1)
        self.assertEqual(SystemConfig.objects.count(), 1)

    def test_save_always_uses_pk_1(self):
        """Any save should force PK=1 (singleton guarantee)."""
        config = SystemConfig()
        config.currency_code = 'USD'
        config.currency_symbol = '$'
        config.denominations = [{'value': '100.00', 'count': 10}]
        config.save()
        self.assertEqual(config.pk, 1)
        self.assertEqual(SystemConfig.objects.count(), 1)

    def test_delete_raises(self):
        """Deleting the config should raise ValueError."""
        config = SystemConfig.get_config()
        with self.assertRaises(ValueError):
            config.delete()


class ProductModelTests(TestCase):
    """Tests for the Product model."""

    def test_product_creation(self):
        product = Product.objects.create(
            name='Test Widget',
            product_id='TEST-001',
            unit_price=Decimal('99.99'),
            tax_percentage=Decimal('18.00'),
            available_stock=50,
        )
        self.assertEqual(product.product_id, 'TEST-001')
        self.assertEqual(product.unit_price, Decimal('99.99'))

    def test_unique_product_id(self):
        """Duplicate product_id should raise IntegrityError."""
        Product.objects.create(
            name='Widget A',
            product_id='DUP-001',
            unit_price=Decimal('10.00'),
            tax_percentage=Decimal('5.00'),
        )
        with self.assertRaises(Exception):  # IntegrityError
            Product.objects.create(
                name='Widget B',
                product_id='DUP-001',
                unit_price=Decimal('20.00'),
                tax_percentage=Decimal('5.00'),
            )


class TransactionModelTests(TestCase):
    """Tests for the Transaction model."""

    def test_uuid_primary_key(self):
        """Transaction PK should be a UUID."""
        product = Product.objects.create(
            name='PK Test',
            product_id='PK-001',
            unit_price=Decimal('100.00'),
            tax_percentage=Decimal('10.00'),
            available_stock=10,
        )
        txn = Transaction.objects.create(
            customer_email='test@example.com',
            subtotal=Decimal('100.00'),
            tax_total=Decimal('10.00'),
            total_amount=Decimal('110.00'),
            paid_amount=Decimal('200.00'),
            change_amount=Decimal('90.00'),
        )
        import uuid
        self.assertIsInstance(txn.id, uuid.UUID)

    def test_line_items_relationship(self):
        """TransactionLineItems should be accessible via related_name."""
        product = Product.objects.create(
            name='Rel Test',
            product_id='REL-001',
            unit_price=Decimal('50.00'),
            tax_percentage=Decimal('10.00'),
            available_stock=10,
        )
        txn = Transaction.objects.create(
            customer_email='rel@example.com',
            subtotal=Decimal('50.00'),
            tax_total=Decimal('5.00'),
            total_amount=Decimal('55.00'),
            paid_amount=Decimal('100.00'),
            change_amount=Decimal('45.00'),
        )
        TransactionLineItem.objects.create(
            transaction=txn,
            product=product,
            product_name=product.name,
            product_id_snapshot=product.product_id,
            quantity=1,
            unit_price=product.unit_price,
            tax_percentage=product.tax_percentage,
            line_subtotal=Decimal('50.00'),
            line_tax=Decimal('5.00'),
            line_total=Decimal('55.00'),
        )
        self.assertEqual(txn.line_items.count(), 1)
        self.assertEqual(txn.line_items.first().product_name, 'Rel Test')
