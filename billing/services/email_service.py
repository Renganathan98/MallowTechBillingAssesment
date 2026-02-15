"""
Email Service — asynchronous invoice delivery.

Emails are sent in a daemon thread so the request-response cycle is
never blocked.  Failures are logged (structured JSON) but do not
crash the application.
"""
import logging
import threading

from decimal import Decimal
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger('billing.services.email')


class EmailService:
    """
    Sends billing invoices asynchronously via SMTP.

    Usage::

        EmailService.send_invoice_async(transaction)
    """

    @staticmethod
    def send_invoice_async(transaction) -> None:
        """
        Fire-and-forget invoice email in a background thread.

        The thread is marked as a daemon so it won't prevent process
        shutdown.
        """
        thread = threading.Thread(
            target=EmailService._send_invoice,
            args=(transaction.id,),
            daemon=True,
        )
        thread.start()

        logger.info(
            'email_send_queued',
            extra={
                'event': 'email_send_queued',
                'transaction_id': str(transaction.id),
                'customer_email': transaction.customer_email,
            },
        )

    @staticmethod
    def _send_invoice(transaction_id) -> None:
        """
        Actual email construction and delivery.

        Runs in a background thread — must import models lazily to
        ensure the ORM is ready.
        """
        try:
            from billing.models import Transaction

            transaction = (
                Transaction.objects
                .select_related()
                .prefetch_related('line_items__product')
                .get(pk=transaction_id)
            )

            context = {
                'transaction': transaction,
                'line_items': transaction.line_items.all(),
            }

            # Try to load the HTML template; fall back to plain text
            try:
                html_body = render_to_string(
                    'billing/email/invoice.html', context,
                )
            except Exception:
                html_body = None

            plain_body = EmailService._build_plain_text(transaction)

            email = EmailMultiAlternatives(
                subject=f'Invoice — Transaction {str(transaction.id)[:8]}',
                body=plain_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[transaction.customer_email],
            )

            if html_body:
                email.attach_alternative(html_body, 'text/html')

            email.send(fail_silently=False)

            logger.info(
                'email_sent_success',
                extra={
                    'event': 'email_sent_success',
                    'transaction_id': str(transaction_id),
                    'customer_email': transaction.customer_email,
                },
            )

        except Exception:
            logger.exception(
                'email_send_failure',
                extra={
                    'event': 'email_send_failure',
                    'transaction_id': str(transaction_id),
                },
            )

    @staticmethod
    def _build_plain_text(transaction) -> str:
        """Build a plain-text fallback invoice."""
        lines = [
            f'Invoice — Transaction {transaction.id}',
            f'Date: {transaction.created_at:%Y-%m-%d %H:%M:%S UTC}',
            '',
            'Items:',
        ]
        for item in transaction.line_items.all():
            lines.append(
                f'  • {item.product_name} ×{item.quantity}'
                f'  @ {item.unit_price} = {item.line_total}'
                f'  (tax {item.tax_percentage}%: {item.line_tax})'
            )

        lines += [
            '',
            f'Subtotal:  {transaction.subtotal}',
            f'Tax:       {transaction.tax_total}',
            f'Total:     {transaction.total_amount}',
            f'Paid:      {transaction.paid_amount}',
            f'Change:    {transaction.change_amount}',
        ]

        if transaction.denomination_breakdown:
            lines.append('')
            lines.append('Change breakdown:')
            for val, cnt in transaction.denomination_breakdown.items():
                lines.append(f'  {val} × {cnt}')

        lines.append('')
        lines.append('Thank you for your purchase!')
        return '\n'.join(lines)
