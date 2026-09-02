from django.core.management.base import BaseCommand

from swap.models import Crop


CROPS = [
    # (name, category, emoji, is_common)
    ('Tomato',            'veg',    '🍅', True),
    ('Cherry Tomato',     'veg',    '🍅', True),
    ('Zucchini',          'veg',    '🥒', True),
    ('Cucumber',          'veg',    '🥒', True),
    ('Pepper',            'veg',    '🫑', True),
    ('Hot Pepper',        'veg',    '🌶️', True),
    ('Eggplant',          'veg',    '🍆', True),
    ('Green Bean',        'veg',    '🫛', True),
    ('Squash',            'veg',    '🎃', True),
    ('Pumpkin',           'veg',    '🎃', True),
    ('Kale',              'salad',  '🥬', True),
    ('Lettuce',           'salad',  '🥬', True),
    ('Spinach',           'salad',  '🥬', True),
    ('Chard',             'salad',  '🥬', True),
    ('Arugula',           'salad',  '🥬', True),
    ('Basil',             'herb',   '🌿', True),
    ('Mint',              'herb',   '🌿', True),
    ('Cilantro',          'herb',   '🌿', True),
    ('Parsley',           'herb',   '🌿', True),
    ('Rosemary',          'herb',   '🌿', True),
    ('Thyme',             'herb',   '🌿', True),
    ('Oregano',           'herb',   '🌿', True),
    ('Sage',              'herb',   '🌿', True),
    ('Strawberry',        'fruit',  '🍓', True),
    ('Blueberry',         'fruit',  '🫐', True),
    ('Raspberry',         'fruit',  '🍇', True),
    ('Apple',             'fruit',  '🍎', False),
    ('Plum',              'fruit',  '🍑', False),
    ('Peach',             'fruit',  '🍑', False),
    ('Pear',              'fruit',  '🍐', False),
    ('Fig',               'fruit',  '🌳', False),
    ('Grape',             'fruit',  '🍇', False),
    ('Cherry',            'fruit',  '🍒', False),
    ('Carrot',            'root',   '🥕', True),
    ('Potato',            'root',   '🥔', True),
    ('Sweet Potato',      'root',   '🍠', True),
    ('Beet',              'root',   '🫜', True),
    ('Radish',            'root',   '🌶️', True),
    ('Turnip',            'root',   '🥬', True),
    ('Onion',             'root',   '🧅', True),
    ('Garlic',            'root',   '🧄', True),
    ('Celery',            'veg',    '🥬', False),
    ('Broccoli',          'veg',    '🥦', True),
    ('Cauliflower',       'veg',    '🥦', True),
    ('Cabbage',           'veg',    '🥬', True),
    ('Brussels Sprout',   'veg',    '🥦', False),
    ('Corn',              'veg',    '🌽', True),
    ('Pea',               'veg',    '🫛', True),
    ('Fava Bean',         'veg',    '🫛', False),
    ('Okra',              'veg',    '🌱', False),
    ('Asparagus',         'veg',    '👍', False),
    ('Rhubarb',           'veg',    '🌱', False),
    ('Sunflower',         'flower', '🌻', True),
    ('Nasturtium',        'flower', '🌺', True),
    ('Marigold',          'flower', '🏵️', True),
    ('Zinnia',            'flower', '🌸', True),
    ('Cosmos',            'flower', '🌼', False),
    ('Calendula',         'flower', '🌼', False),
    ('Seedling',          'seed',   '🌱', True),
    ('Garden Seed Packet','seed',   '🌰', True),
    ('Sourdough Starter', 'other',  '🍞', True),
    ('Compost',           'other',  '♻️', True),
    ('Worm Castings',     'other',  '🪱', True),
    ('Eggs',              'other',  '🥚', True),
    ('Honey',             'other',  '🍯', True),
    ('Cut Flowers',       'flower', '💐', True),
    ('Kombucha Scoby',    'other',  '🫙', True),
    ('Preserves & Jams',  'other',  '🍯', False),
    ('Salsa',             'other',  '🥫', False),
    ('Pickles',           'other',  '🥒', False),
    ('Ferments',          'other',  '🫙', False),
]


class Command(BaseCommand):
    help = 'Seed (or update) the crop catalog for The Swap.'

    def handle(self, *args, **options):
        added = updated = 0
        for name, category, emoji, is_common in CROPS:
            obj, created = Crop.objects.update_or_create(
                name=name,
                defaults={'category': category, 'emoji': emoji, 'is_common': is_common},
            )
            if created:
                added += 1
            else:
                updated += 1
        self.stdout.write(self.style.SUCCESS(
            f'Crop catalog: {added} added, {updated} updated, {Crop.objects.count()} total.'
        ))