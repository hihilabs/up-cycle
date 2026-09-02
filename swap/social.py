"""Auto-posts new Swap listings to social — same shape as Community
Playlist's board/social.py (Bluesky + Discord + Buffer), ported for a single
listing type instead of CP's several. Every channel no-ops safely if its
settings aren't configured, so this never blocks a listing from posting.

Entry point: post_listing(listing) -> (bsky_ok, discord_ok, buffer_ok)
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone as dt_tz

SS_BASE = 'https://seedlingsociety.com'

TYPE_ICONS = {'extra': '🌱 EXTRA', 'want': '🔍 LOOKING FOR'}


# ── Bluesky low-level (generic AT-Proto calls, no Seedling-specific coupling) ──

def _bsky_post(path, payload, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    req = urllib.request.Request(
        f'https://bsky.social/xrpc/{path}',
        data=json.dumps(payload).encode(),
        headers=headers,
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def _bsky_session():
    from django.conf import settings
    handle   = getattr(settings, 'BLUESKY_HANDLE', '')
    password = getattr(settings, 'BLUESKY_APP_PASSWORD', '')
    if not handle or not password:
        return None, None
    data = _bsky_post('com.atproto.server.createSession',
                      {'identifier': handle, 'password': password})
    return data['accessJwt'], data['did']


def _bsky_upload_blob(image_url, token):
    try:
        req = urllib.request.Request(image_url,
            headers={'User-Agent': 'SeedlingSociety/1.0 (seedlingsociety.com)'})
        with urllib.request.urlopen(req, timeout=15) as r:
            img_data = r.read()
            ctype = r.headers.get('Content-Type', 'image/jpeg').split(';')[0]
        upload = urllib.request.Request(
            'https://bsky.social/xrpc/com.atproto.repo.uploadBlob',
            data=img_data,
            headers={'Content-Type': ctype, 'Authorization': f'Bearer {token}'},
            method='POST',
        )
        with urllib.request.urlopen(upload, timeout=20) as r:
            return json.loads(r.read()).get('blob')
    except Exception:
        return None


def _bsky_facets(text, links=(), hashtags=()):
    tb = text.encode('utf-8')
    facets = []
    for url in links:
        b = url.encode('utf-8')
        idx = tb.find(b)
        if idx < 0:
            continue
        facets.append({
            '$type': 'app.bsky.richtext.facet',
            'index': {'byteStart': idx, 'byteEnd': idx + len(b)},
            'features': [{'$type': 'app.bsky.richtext.facet#link', 'uri': url}],
        })
    for tag in hashtags:
        b = tag.encode('utf-8')
        idx = tb.find(b)
        if idx < 0:
            continue
        facets.append({
            '$type': 'app.bsky.richtext.facet',
            'index': {'byteStart': idx, 'byteEnd': idx + len(b)},
            'features': [{'$type': 'app.bsky.richtext.facet#tag',
                          'tag': tag.lstrip('#')}],
        })
    return facets or None


def _bsky_create(token, did, text, facets=None, embed=None):
    record = {
        '$type':     'app.bsky.feed.post',
        'text':      text[:300],
        'createdAt': datetime.now(dt_tz.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'),
        'langs':     ['en-US'],
    }
    if facets:
        record['facets'] = facets
    if embed:
        record['embed'] = embed
    result = _bsky_post('com.atproto.repo.createRecord', {
        'repo': did, 'collection': 'app.bsky.feed.post', 'record': record,
    }, token=token)
    return result.get('uri', ''), result.get('cid', '')


def _post_listing_bluesky(listing):
    try:
        token, did = _bsky_session()
        if not token:
            return False

        url = f'{SS_BASE}{listing.get_absolute_url()}'
        label = TYPE_ICONS.get(listing.listing_type, '🌱')
        qty = f' · {listing.quantity} {listing.unit_label}' if listing.quantity else ''
        hood = f' · {listing.area}' if listing.area else ''
        tags = '#SeedlingSociety #PDXGarden'
        body_preview = (listing.notes or '')[:140].strip()

        text = f'{label} — {listing.crop.name}{qty}{hood}\n\n{body_preview}\n\n{url}\n\n{tags}'
        text = text[:300]

        tag_list = [t for t in tags.split() if t.startswith('#')]
        facets = _bsky_facets(text, links=[url], hashtags=tag_list)

        embed = {
            '$type': 'app.bsky.embed.external',
            'external': {
                'uri':         url,
                'title':       f'{label} — {listing.crop.name}',
                'description': body_preview,
            },
        }
        if listing.photo:
            thumb = _bsky_upload_blob(f'{SS_BASE}{listing.photo.url}', token)
            if thumb:
                embed['external']['thumb'] = thumb

        _bsky_create(token, did, text, facets=facets, embed=embed)
        return True
    except Exception as e:
        print(f'[Bluesky] listing post failed: {e}')
        return False


# ── Discord ─────────────────────────────────────────────────────────────────

def _discord_send(webhook_url, payload):
    if not webhook_url:
        return False
    try:
        req = urllib.request.Request(
            webhook_url,
            data=json.dumps(payload).encode(),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=10):
            return True
    except Exception as e:
        print(f'[Discord] send failed: {e}')
        return False


def _post_listing_discord(listing):
    from django.conf import settings
    webhook = getattr(settings, 'DISCORD_WEBHOOK_SWAP', '')
    if not webhook:
        return False

    url   = f'{SS_BASE}{listing.get_absolute_url()}'
    color = 0x93a374 if listing.listing_type == 'extra' else 0xc2a262
    label = TYPE_ICONS.get(listing.listing_type, 'Listing')
    img   = f'{SS_BASE}{listing.photo.url}' if listing.photo else None

    embed = {
        'title':       f'{label} — {listing.crop.name}',
        'url':         url,
        'description': (listing.notes or '')[:400],
        'color':       color,
        'author':      {'name': '🌱 The Swap — Seedling Society'},
        'footer':      {'text': f'Posted by {listing.member.get_username()} · seedlingsociety.com'},
        'timestamp':   listing.created_at.strftime('%Y-%m-%dT%H:%M:%SZ'),
    }
    if img:
        embed['thumbnail'] = {'url': img}
    fields = []
    if listing.quantity:
        fields.append({'name': 'Quantity', 'value': f'{listing.quantity} {listing.unit_label}', 'inline': True})
    if listing.area:
        fields.append({'name': 'Area', 'value': listing.area, 'inline': True})
    if fields:
        embed['fields'] = fields

    return _discord_send(webhook, {'embeds': [embed]})


# ── Buffer (queued publishing — FB/IG/Threads) ─────────────────────────────────
# Andrew: add real channel IDs here once Seedling Society's accounts are
# connected in Buffer (same lookup CP used — Buffer's GraphQL API, personal
# key token). Empty by default so this silently no-ops until then.

BUFFER_GQL = 'https://api.buffer.com/graphql'
BUFFER_CHANNELS = {
    # 'instagram': '<channel id>',
    # 'facebook':  '<channel id>',
    # 'threads':   '<channel id>',
}
_BUFFER_META = {
    'instagram': {'instagram': {'type': 'post', 'shouldShareToFeed': True}},
    'facebook':  {'facebook':  {'type': 'post'}},
    'threads':   {'threads':   {'type': 'post'}},
}
_BUFFER_MUTATION = """
mutation CreatePost($input: CreatePostInput!) {
    createPost(input: $input) {
        __typename
        ... on PostActionSuccess { post { id status } }
        ... on UnexpectedError   { message }
        ... on InvalidInputError { message }
        ... on LimitReachedError { message }
    }
}
"""


def _buffer_post_channel(token, channel_key, text, image_urls=None):
    channel_id = BUFFER_CHANNELS.get(channel_key)
    if not channel_id:
        return False
    if channel_key == 'instagram' and not image_urls:
        return False

    inp = {
        'channelId':      channel_id,
        'text':           text[:2000],
        'schedulingType': 'automatic',
        'mode':           'addToQueue',
        'metadata':       _BUFFER_META.get(channel_key, {}),
    }
    if image_urls:
        inp['assets'] = [{'image': {'url': u}} for u in image_urls]

    payload = json.dumps({'query': _BUFFER_MUTATION, 'variables': {'input': inp}}).encode()
    req = urllib.request.Request(
        BUFFER_GQL, data=payload,
        headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {token}'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            result = json.loads(r.read())
        return result.get('data', {}).get('createPost', {}).get('__typename') == 'PostActionSuccess'
    except Exception as e:
        print(f'[Buffer:{channel_key}] request failed: {e}')
        return False


def post_buffer_listing(listing):
    from django.conf import settings
    token = getattr(settings, 'BUFFER_ACCESS_TOKEN', '')
    if not token or not BUFFER_CHANNELS:
        return False

    url   = f'{SS_BASE}{listing.get_absolute_url()}'
    label = TYPE_ICONS.get(listing.listing_type, '🌱')
    qty   = f' · {listing.quantity} {listing.unit_label}' if listing.quantity else ''
    text  = (f'{label} — {listing.crop.name}{qty}\n\n'
             f'{(listing.notes or "")[:220]}\n\n{url}\n\n#SeedlingSociety #PDXGarden')
    img_urls = [f'{SS_BASE}{listing.photo.url}'] if listing.photo else None

    results = []
    targets = list(BUFFER_CHANNELS.keys())
    for i, ch in enumerate(targets):
        results.append(_buffer_post_channel(token, ch, text, image_urls=img_urls))
        if i < len(targets) - 1:
            time.sleep(0.5)
    return any(results)


# ── Entry point ─────────────────────────────────────────────────────────────

def post_listing(listing):
    """Post a new Swap listing to Bluesky + Discord + Buffer. Returns a
    (bsky_ok, discord_ok, buffer_ok) tuple; each channel is independently
    safe to skip if unconfigured."""
    return (
        _post_listing_bluesky(listing),
        _post_listing_discord(listing),
        post_buffer_listing(listing),
    )
