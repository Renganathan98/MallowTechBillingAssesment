"""
Custom template tags for the billing app.
"""
from django import template

register = template.Library()


@register.filter
def currency(value, symbol='₹'):
    """Format a numeric value as currency: ₹1,234.56"""
    try:
        return f'{symbol}{value:,.2f}'
    except (ValueError, TypeError):
        return value
