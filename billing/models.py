"""
Models for the Billing System.

Design decisions
────────────────
• SystemConfig   – Singleton holding currency info and denomination inventory
                   as a JSONField.  No separate denomination table.
• Product        – Catalogue with stock tracking.  Decimal for all money fields.
• Transaction    – UUID primary key for idempotency / audit.  Snapshots all
                   monetary values at time of billing.
• TransactionLineItem – Per-product detail tied to a Transaction.  Snapshots
                   product name, price, and tax so that historical bills remain
                   accurate even if the product catalogue changes later.
"""
import uuid

from django.core.validators import MinValueValidator
from django.db import models


# ---------------------------------------------------------------------------
# SystemConfig — singleton, single source of truth for currency + denominations
# ---------------------------------------------------------------------------
class SystemConfig(models.Model):
    """
    Singleton configuration row.

    ``denominations`` stores a JSON list sorted by value descending::

        [
            {"value": "2000.00", "count": 50},
            {"value": "500.00",  "count": 100},
            ...
        ]

    • ``value`` — string representation of Decimal denomination face value.
    • ``count`` — integer, how many of that denomination are currently
      available in the cash register.
    """

    currency_code = models.CharField(
        max_length=3,
        default='INR',
        help_text='ISO 4217 currency code (e.g. INR, USD)',
    )
    currency_symbol = models.CharField(
        max_length=5,
        default='₹',
        help_text='Symbol displayed in the UI',
    )
    denominations = models.JSONField(
        default=list,
        help_text=(
            'JSON list of {\"value\": \"<decimal>\", \"count\": <int>} objects, '
            'sorted by value descending.'
        ),
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'System Configuration'
        verbose_name_plural = 'System Configuration'

    def __str__(self):
        return f'SystemConfig (currency={self.currency_code})'

    # ---- singleton helpers ----
    def save(self, *args, **kwargs):
        """Force PK=1 so only one row ever exists."""
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """Prevent deletion of the singleton."""
        raise ValueError('SystemConfig cannot be deleted.')

    @classmethod
    def get_config(cls):
        """Return the singleton, creating one with safe defaults if needed."""
        config, _ = cls.objects.get_or_create(pk=1)
        return config


# ---------------------------------------------------------------------------
# Product
# ---------------------------------------------------------------------------
class Product(models.Model):
    name = models.CharField(max_length=255)
    product_id = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        help_text='Unique human-readable product identifier',
    )
    available_stock = models.PositiveIntegerField(default=0)
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    tax_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text='Tax percentage applied to each unit (e.g. 18.00 = 18%)',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.name} ({self.product_id})'


# ---------------------------------------------------------------------------
# Transaction
# ---------------------------------------------------------------------------
class Transaction(models.Model):
    """
    Represents a completed billing transaction.

    UUID primary key serves as the public transaction identifier and
    provides built-in idempotency.
    """

    class Status(models.TextChoices):
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer_email = models.EmailField(db_index=True)

    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2)
    change_amount = models.DecimalField(max_digits=12, decimal_places=2)

    denomination_breakdown = models.JSONField(
        default=dict,
        help_text='Map of denomination value → count used for change',
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.COMPLETED,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def rounded_total(self):
        """Returns the total amount rounded down to the nearest integer."""
        return int(self.total_amount)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Transaction {self.id} — {self.customer_email}'


# ---------------------------------------------------------------------------
# Transaction Line Item
# ---------------------------------------------------------------------------
class TransactionLineItem(models.Model):
    """
    Snapshot of a single product line within a Transaction.

    All price/tax fields are snapshotted at billing time so that the
    historical record is immutable even if catalogue prices change.
    """

    transaction = models.ForeignKey(
        Transaction,
        on_delete=models.CASCADE,
        related_name='line_items',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='transaction_lines',
    )

    # Snapshots (audit trail — independent of future catalogue changes)
    product_name = models.CharField(max_length=255)
    product_id_snapshot = models.CharField(max_length=50)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    tax_percentage = models.DecimalField(max_digits=5, decimal_places=2)

    # Computed at billing time
    line_subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    line_tax = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.product_name} ×{self.quantity}'
