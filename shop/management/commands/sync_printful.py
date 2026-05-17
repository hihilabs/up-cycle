"""
management command: python manage.py sync_printful

Syncs all Printful store products + their variants into the local DB.
"""
from django.core.management.base import BaseCommand
from shop.models import Product, ProductVariant
from shop.printful import get_products, get_product


def _variant_label(v):
    """Return a short display label for a sync_variant, e.g. 'Black / S'."""
    # Printful puts the variant label in v['product']['name']
    label = (v.get('product') or {}).get('name', '').strip()
    if label:
        return label
    # Fallback: strip product name prefix from full name
    full = v.get('name', '')
    if ' - ' in full:
        return full.split(' - ', 1)[1].strip()
    return full


class Command(BaseCommand):
    help = 'Sync all Printful products and variants into the local DB'

    def handle(self, *args, **options):
        raw = get_products()
        self.stdout.write(f'Printful API: {len(raw)} products')

        created = updated = var_created = var_updated = 0

        for item in raw:
            pid       = item['id']
            name      = item['name']
            thumbnail = item.get('thumbnail_url', '')

            price      = None
            image_url  = thumbnail
            variants   = []

            try:
                detail   = get_product(pid)
                variants = detail.get('sync_variants', [])
                if variants:
                    v = variants[0]
                    try:
                        price = float(v.get('retail_price') or 0) or None
                    except (TypeError, ValueError):
                        pass
                    for f in v.get('files', []):
                        if f.get('type') == 'preview':
                            image_url = f.get('preview_url') or f.get('url') or image_url
                            break
            except Exception as exc:
                self.stdout.write(self.style.WARNING(
                    f'  variant fetch failed for {name}: {exc}'))

            obj, was_created = Product.objects.get_or_create(
                printful_id=pid,
                defaults={
                    'name':          name,
                    'thumbnail_url': thumbnail,
                    'image_url':     image_url,
                    'price_usdt':    price,
                    'is_active':     False,
                }
            )
            if was_created:
                created += 1
                self.stdout.write(f'  + (inactive) {name}  ${price}')
            else:
                obj.name          = name
                obj.thumbnail_url = thumbnail
                obj.image_url     = image_url
                obj.price_usdt    = price
                obj.save(update_fields=['name', 'thumbnail_url', 'image_url', 'price_usdt'])
                updated += 1
                self.stdout.write(f'  ~ {name}  ${price}')

            # ── Sync variants ────────────────────────────────────────────
            seen_ids = []
            for v in variants:
                if v.get('is_ignored'):
                    continue
                sync_id     = v['id']
                pf_var_id   = v.get('variant_id', 0)
                label       = _variant_label(v)
                try:
                    var_price = float(v.get('retail_price') or 0) or None
                except (TypeError, ValueError):
                    var_price = None

                pv, pv_created = ProductVariant.objects.get_or_create(
                    sync_variant_id=sync_id,
                    defaults={
                        'product':             obj,
                        'printful_variant_id': pf_var_id,
                        'name':                label,
                        'price':               var_price,
                        'in_stock':            True,
                    }
                )
                if not pv_created:
                    pv.printful_variant_id = pf_var_id
                    pv.name               = label
                    pv.price              = var_price
                    pv.save(update_fields=['printful_variant_id', 'name', 'price'])
                    var_updated += 1
                else:
                    var_created += 1
                seen_ids.append(sync_id)

            # Mark variants not in this sync as out of stock
            if seen_ids:
                ProductVariant.objects.filter(product=obj).exclude(
                    sync_variant_id__in=seen_ids
                ).update(in_stock=False)

        self.stdout.write(self.style.SUCCESS(
            f'Done — {created} products created, {updated} updated; '
            f'{var_created} variants created, {var_updated} updated.'
        ))
