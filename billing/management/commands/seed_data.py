"""
Management command to seed initial data for development and testing.

Creates:
  1. A SystemConfig singleton with INR denominations.
  2. A set of sample products.
  3. A Django superuser (if one doesn't exist).

Usage:
    python manage.py seed_data
"""
from django.core.management.base import BaseCommand
from billing.models import Product, SystemConfig


class Command(BaseCommand):
    help = 'Seed the database with sample products and system configuration.'

    def handle(self, *args, **options):
        self._seed_system_config()
        self._seed_products()
        self._create_superuser()
        self.stdout.write(self.style.SUCCESS('✓ Seed data loaded successfully.'))

    def _seed_system_config(self):
        config = SystemConfig.get_config()
        if not config.denominations:
            config.currency_code = 'INR'
            config.currency_symbol = '₹'
            config.denominations = [
                {'value': '2000.00', 'count': 20},
                {'value': '500.00',  'count': 50},
                {'value': '200.00',  'count': 50},
                {'value': '100.00',  'count': 100},
                {'value': '50.00',   'count': 100},
                {'value': '20.00',   'count': 200},
                {'value': '10.00',   'count': 200},
                {'value': '5.00',    'count': 300},
                {'value': '2.00',    'count': 300},
                {'value': '1.00',    'count': 500},
            ]
            config.save()
            self.stdout.write(self.style.SUCCESS('  → SystemConfig created with INR denominations.'))
        else:
            self.stdout.write('  → SystemConfig already exists, skipping.')

    def _seed_products(self):
        sample_products = [
            {'name': 'Wireless Mouse',     'product_id': 'ELEC-001', 'unit_price': '599.00',  'tax_percentage': '18.00', 'available_stock': 50},
            {'name': 'Mechanical Keyboard', 'product_id': 'ELEC-002', 'unit_price': '2499.00', 'tax_percentage': '18.00', 'available_stock': 30},
            {'name': 'USB-C Hub',           'product_id': 'ELEC-003', 'unit_price': '1299.00', 'tax_percentage': '18.00', 'available_stock': 40},
            {'name': 'HDMI Cable 2m',       'product_id': 'ELEC-004', 'unit_price': '349.00',  'tax_percentage': '12.00', 'available_stock': 100},
            {'name': 'Notebook (A4)',       'product_id': 'STAT-001', 'unit_price': '80.00',   'tax_percentage': '5.00',  'available_stock': 200},
            {'name': 'Ballpoint Pen Pack',  'product_id': 'STAT-002', 'unit_price': '120.00',  'tax_percentage': '5.00',  'available_stock': 150},
            {'name': 'Desk Lamp LED',       'product_id': 'HOME-001', 'unit_price': '899.00',  'tax_percentage': '12.00', 'available_stock': 25},
            {'name': 'Water Bottle 1L',     'product_id': 'HOME-002', 'unit_price': '250.00',  'tax_percentage': '5.00',  'available_stock': 80},
        ]

        created = 0
        for data in sample_products:
            _, was_created = Product.objects.get_or_create(
                product_id=data['product_id'],
                defaults=data,
            )
            if was_created:
                created += 1

        self.stdout.write(self.style.SUCCESS(f'  → {created} products created, {len(sample_products) - created} already existed.'))

    def _create_superuser(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        if not User.objects.filter(is_superuser=True).exists():
            User.objects.create_superuser(
                username='admin',
                email='admin@example.com',
                password='admin123',
            )
            self.stdout.write(self.style.SUCCESS('  → Superuser created (admin / admin123).'))
        else:
            self.stdout.write('  → Superuser already exists, skipping.')
