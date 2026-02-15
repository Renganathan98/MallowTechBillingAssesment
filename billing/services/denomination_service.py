"""
Denomination Service — change calculation using a greedy algorithm.

All denomination values from SystemConfig are read dynamically.
No hardcoded denomination values anywhere in this module.
"""
import logging
from decimal import Decimal, ROUND_DOWN
from typing import Any

logger = logging.getLogger('billing.services.denomination')


class InsufficientDenominationError(Exception):
    """Raised when the available denominations cannot cover the exact change."""
    pass


class DenominationService:
    """
    Stateless service for denomination-related calculations.

    The greedy algorithm picks the largest denomination first and uses
    as many of that denomination as possible before moving to the next
    smaller one.  This is optimal for standard currency systems where
    each denomination is a multiple of the next smaller one.
    """

    @staticmethod
    def calculate_change_breakdown(
        change_amount: Decimal,
        denominations: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Compute how to distribute *change_amount* using *denominations*.

        Parameters
        ----------
        change_amount : Decimal
            The total change to return to the customer.  Must be >= 0.
        denominations : list[dict]
            List of ``{"value": "<decimal_str>", "count": <int>}`` dicts,
            **sorted by value descending** (largest first).

        Returns
        -------
        list[dict]
            Each dict has ``{"value": "<decimal_str>", "count": <int>}``
            representing the number of each denomination to give as change.
            Only denominations with count > 0 are included.

        Raises
        ------
        InsufficientDenominationError
            If the available denominations cannot exactly cover *change_amount*.
        """
        if change_amount < 0:
            raise ValueError('change_amount must not be negative')

        if change_amount == Decimal('0'):
            return []

        remaining = change_amount
        breakdown: list[dict[str, Any]] = []

        # Sort descending by value (defensive — caller should pre-sort)
        sorted_denoms = sorted(
            denominations,
            key=lambda d: Decimal(str(d['value'])),
            reverse=True,
        )

        for denom in sorted_denoms:
            denom_value = Decimal(str(denom['value']))
            available_count = int(denom['count'])

            if denom_value <= 0 or available_count <= 0:
                continue

            # How many of this denomination do we need?
            needed = int((remaining / denom_value).to_integral_value(rounding=ROUND_DOWN))
            use_count = min(needed, available_count)

            if use_count > 0:
                breakdown.append({
                    'value': str(denom_value),
                    'count': use_count,
                })
                remaining -= denom_value * use_count

            if remaining == Decimal('0'):
                break

        if remaining != Decimal('0'):
            logger.warning(
                'denomination_shortfall',
                extra={
                    'event': 'denomination_shortfall',
                    'remaining': str(remaining),
                    'change_amount': str(change_amount),
                },
            )
            raise InsufficientDenominationError(
                f'Cannot provide exact change. '
                f'Remaining {remaining} cannot be covered by available denominations.'
            )

        logger.debug(
            'change_breakdown_computed',
            extra={
                'event': 'change_breakdown_computed',
                'change_amount': str(change_amount),
                'breakdown': breakdown,
            },
        )
        return breakdown

    @staticmethod
    def apply_change_to_inventory(
        denominations: list[dict[str, Any]],
        breakdown: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Return a **new** denomination list with counts decremented by
        *breakdown* (change given out from the register).

        Does **not** mutate the input lists.
        """
        # Build a lookup for quick access
        breakdown_map: dict[str, int] = {
            str(b['value']): int(b['count']) for b in breakdown
        }

        updated: list[dict[str, Any]] = []
        for denom in denominations:
            val = str(denom['value'])
            current_count = int(denom['count'])
            used = breakdown_map.get(val, 0)
            updated.append({
                'value': val,
                'count': current_count - used,
            })

        return updated
