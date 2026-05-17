import logging
from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(queue='low')
def sync_printful_products():
    """Sync all Printful products into the local DB."""
    from shop.models import Product
    from shop.printful import get_products, get_product

    try:
        raw = get_products()
    except Exception as exc:
        logger.error('Printful sync failed: %s', exc)
        return 0

    created = updated = 0
    for item in raw:
        pid = item['id']
        price = None
        image_url = item.get('thumbnail_url', '')
        try:
            detail = get_product(pid)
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
            logger.warning('Printful variant fetch failed for %s: %s', item['name'], exc)

        obj, was_created = Product.objects.get_or_create(
            printful_id=pid,
            defaults={
                'name':          item['name'],
                'thumbnail_url': item.get('thumbnail_url', ''),
                'image_url':     image_url,
                'price_usdt':    price,
                'is_active':     False,  # enable in admin to publish
            }
        )
        if was_created:
            created += 1
        else:
            # Update data only — never touch is_active
            obj.name          = item['name']
            obj.thumbnail_url = item.get('thumbnail_url', '')
            obj.image_url     = image_url
            obj.price_usdt    = price
            obj.save(update_fields=['name', 'thumbnail_url', 'image_url', 'price_usdt'])
            updated += 1

    logger.info('Printful sync: %d created, %d updated', created, updated)
    return created + updated
