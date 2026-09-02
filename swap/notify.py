"""Email alerts for The Swap. Every event mails the affected member whenever
they have an email on file — silent no-op otherwise. Email never leaves your
SMTP config (settings.py falls back to the console backend)."""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

logger = logging.getLogger(__name__)


def _base_url():
    host = getattr(settings, 'ALLOWED_HOSTS', ['seedlingsociety.com'])
    host = host[0] if host else 'seedlingsociety.com'
    return f'https://{host}'


def _recipients(user):
    email = getattr(user, 'email', '').strip()
    return [email] if email else []


def _send(user, subject, text, html=None):
    to = _recipients(user)
    if not to:
        return
    try:
        send_mail(
            subject=subject,
            message=text,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=to,
            html_message=html,
            fail_silently=True,
        )
    except Exception as exc:  # never break a swap over email
        logger.warning('swap email failed (%s): %s', subject, exc)


def _push(user, title, body, url):
    try:
        from accounts.push import send_push
        send_push(user, title, body, url)
    except Exception as exc:  # never break a swap over a push failure
        logger.warning('swap push failed (%s): %s', title, exc)


def _offer_text(thread):
    listing = thread.listing
    url = f'{_base_url()}{thread.get_absolute_url()}'
    who = thread.initiator.get_full_name() or thread.initiator.username
    note = thread.offer_note.strip() or 'See the thread for their offer.'
    return f'''Hi,

{who} just proposed a swap for your listing:

  {listing.get_listing_type_display()}: {listing.crop.name}
  Their offer: {note}

Reply in The Swap to accept, decline, or ask questions:
{url}

— Seedling Society
''', url


def notify_new_proposal(thread):
    listing = thread.listing
    text, url = _offer_text(thread)
    who = thread.initiator.get_full_name() or thread.initiator.username
    html = (
        f'<p>Hi,</p>'
        f'<p><strong>{who}</strong> just proposed a swap for your listing '
        f'<strong>{listing.get_listing_type_display()}: {listing.crop.name}</strong>.</p>'
        f'<p><a href="{url}">Reply in The Swap</a> to accept, decline, or ask questions.</p>'
    )
    _send(listing.member,
          f'🔁 Swap proposal for your {listing.crop.name}',
          text, html)
    _push(listing.member, '🔁 New swap proposal',
          f'{who} wants to swap for your {listing.crop.name}', url)


def notify_new_message(thread, message, recipient):
    who = message.sender.get_full_name() or message.sender.username
    url = f'{_base_url()}{thread.get_absolute_url()}'
    text = (f'Hi,\n\n{who} sent you a message about the swap '
            f'"{thread.listing.crop.name}":\n\n"{message.body}"\n\n'
            f'Reply here: {url}\n\n— Seedling Society')
    html = (
        f'<p>Hi,</p>'
        f'<p><strong>{who}</strong> sent you a message about '
        f'<strong>{thread.listing.crop.name}</strong>:</p>'
        f'<blockquote style="border-left:3px solid #2d6a4f;padding-left:10px;color:#333;">'
        f'{message.body}</blockquote>'
        f'<p><a href="{url}">Open the thread</a></p>'
    )
    _send(recipient, f'💬 New message — {thread.listing.crop.name}', text, html)
    _push(recipient, f'💬 {who}', message.body[:120], url)


def notify_accepted(thread):
    url = f'{_base_url()}{thread.get_absolute_url()}'
    listing = thread.listing
    who = listing.member.get_full_name() or listing.member.username
    text = (f'Hi,\n\n{who} accepted your swap for "{listing.crop.name}". '
            f'Sort out the handoff in your thread:\n{url}\n\n'
            'When it\u2019s done, close it out so everyone else sees the swap is gone.\n\n'
            '— Seedling Society')
    html = (
        f'<p>Hi,</p>'
        f'<p><strong>{who}</strong> accepted your swap for '
        f'<strong>{listing.crop.name}</strong>.</p>'
        f'<p><a href="{url}">Sort out the handoff in your thread</a> — and close it '
        f'out once you\u2019ve swapped.</p>'
    )
    _send(thread.initiator, f'✅ Swap accepted — {listing.crop.name}', text, html)
    _push(thread.initiator, '✅ Swap accepted', f'{who} accepted your swap for {listing.crop.name}', url)


def notify_declined(thread):
    url = f'{_base_url()}{thread.get_absolute_url()}'
    listing = thread.listing
    who = listing.member.get_full_name() or listing.member.username
    text = (f'Hi,\n\n{who} declined your swap for "{listing.crop.name}". '
            'No hard feelings — other listings will keep coming up.\n\n— Seedling Society')
    html = (
        f'<p>Hi,</p>'
        f'<p><strong>{who}</strong> declined your swap for '
        f'<strong>{listing.crop.name}</strong>.</p>'
        f'<p>Other listings will keep coming up — happy growing.</p>'
    )
    _send(thread.initiator, f'🙈 Swap declined — {listing.crop.name}', text, html)
    _push(thread.initiator, '🙈 Swap declined', f'{who} declined your swap for {listing.crop.name}', url)


def notify_completed(thread):
    url = f'{_base_url()}{thread.get_absolute_url()}'
    listing = thread.listing
    who = listing.member.get_full_name() or listing.member.username
    text = (f'Hi,\n\n{who} marked your swap for "{listing.crop.name}" complete. '
            'Nice one — keep the board rolling.\n\n— Seedling Society')
    html = (
        f'<p>Hi,</p>'
        f'<p><strong>{who}</strong> marked your swap for '
        f'<strong>{listing.crop.name}</strong> complete.</p>'
        f'<p>Nice one. Keep the board rolling.</p>'
    )
    _send(thread.initiator, f'🎉 Swap complete — {listing.crop.name}', text, html)


def notify_help(user, subject, text):
    """Generic one-off alert (e.g. welcome note)."""
    _send(user, subject, text,
          f'<p>{text.replace(chr(10), "<br>")}</p>')