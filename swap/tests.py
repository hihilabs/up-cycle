from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from shop.models import SiteSettings

from .models import Crop, GardenEntry, SwapListing, SwapThread, SwapMessage

User = get_user_model()


def make_crop(name='Tomato', **kw):
    defaults = {'category': 'veg', 'emoji': '🍅', 'is_common': True}
    defaults.update(kw)
    return Crop.objects.get_or_create(name=name, defaults=defaults)[0]


class SwapTests(TestCase):
    def setUp(self):
        SiteSettings.load()
        self.alice = User.objects.create_user('alice', 'alice@example.com', 'pass')
        self.alice.profile.area = 'SE Portland'
        self.alice.profile.garden_name = 'Alice\u2019s Patch'
        self.alice.profile.save()
        self.bob = User.objects.create_user('bob', 'bob@example.com', 'pass')
        self.bob.profile.area = 'NE Portland'
        self.bob.profile.save()

        self.tomato = make_crop('Tomato')
        make_crop('Zucchini', emoji='🥒')
        self.default_expires = timezone.now() + timedelta(days=365)

    def login(self, user):
        self.client.force_login(user)

    def _listing(self, owner, **kw):
        defaults = dict(
            listing_type=SwapListing.TYPE_EXTRA,
            crop=self.tomato,
            quantity=5,
            unit_label='lb',
            expires_at=self.default_expires,
        )
        defaults.update(kw)
        return SwapListing.objects.create(member=owner, **defaults)

    # ── access ──────────────────────────────────────────────────────────────

    def test_board_requires_login(self):
        resp = self.client.get(reverse('swap:board'))
        self.assertEqual(resp.status_code, 302)

    def test_board_shows_open(self):
        self._listing(self.alice)
        self.login(self.bob)
        resp = self.client.get(reverse('swap:board'))
        self.assertContains(resp, 'Tomato')

    def test_wants_board(self):
        self._listing(self.alice, listing_type=SwapListing.TYPE_WANT)
        self.login(self.bob)
        resp = self.client.get(reverse('swap:wants'))
        self.assertContains(resp, 'Tomato')

    def test_own_listing_not_visible_to_self_as_offer(self):
        listing = self._listing(self.alice)
        self.login(self.alice)
        resp = self.client.get(listing.get_absolute_url())
        self.assertContains(resp, 'This is your listing.')

    # ── garden ──────────────────────────────────────────────────────────────

    def test_add_to_garden_then_post_extra(self):
        self.login(self.alice)
        self.client.post(reverse('swap:garden-add'), {
            'crop': self.tomato.id, 'season': 'summer', 'status': 'harvesting',
        })
        self.assertEqual(GardenEntry.objects.count(), 1)
        entry = GardenEntry.objects.get(member=self.alice)
        self.client.post(reverse('swap:new'), {
            'listing_type': SwapListing.TYPE_EXTRA,
            'crop': self.tomato.id,
            'quantity': 3,
            'unit_label': 'lb',
            'expires_at': timezone.localtime(timezone.now() + timedelta(days=3)).isoformat(),
            'from_garden': str(entry.pk),
        })
        listing = SwapListing.objects.get(member=self.alice)
        self.assertEqual(listing.garden_entry, entry)

    def test_duplicate_garden_entry_rejected(self):
        self.login(self.alice)
        self.client.post(reverse('swap:garden-add'), {
            'crop': self.tomato.id, 'season': 'summer', 'status': 'growing',
        })
        resp = self.client.post(reverse('swap:garden-add'), {
            'crop': self.tomato.id, 'season': 'summer', 'status': 'growing',
        })
        self.assertContains(resp, 'already have this crop')

    # ── offer & thread flow ─────────────────────────────────────────────────

    def test_propose_swap_creates_thread_and_emails(self):
        listing = self._listing(self.alice)
        self.login(self.bob)
        resp = self.client.post(reverse('swap:propose', kwargs={'pk': listing.pk}), {
            'message': 'Two jars of passata for a basket of tomatoes?',
        })
        thread = SwapThread.objects.get(listing=listing, initiator=self.bob)
        self.assertRedirects(resp, reverse('swap:thread', kwargs={'pk': thread.pk}))
        self.assertTrue(SwapMessage.objects.filter(thread=thread, sender=self.bob).exists())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('swap proposal', mail.outbox[0].subject.lower())

    def test_accept_swap_locks_listing_and_notifies(self):
        listing = self._listing(self.alice)
        other = self._listing(self.alice, crop=make_crop('Zucchini', emoji='🥒'))
        thread = SwapThread.objects.create(listing=listing, initiator=self.bob,
                                           offer_note='passata')
        # another competing offer on the same listing
        SwapThread.objects.create(listing=listing, initiator=self.alice,
                                  offer_note='competing')
        self.login(self.alice)
        resp = self.client.post(reverse('swap:thread-accept', kwargs={'pk': thread.pk}))
        self.assertRedirects(resp, reverse('swap:thread', kwargs={'pk': thread.pk}))
        thread.refresh_from_db()
        listing.refresh_from_db()
        self.assertEqual(thread.status, SwapThread.STATUS_ACCEPTED)
        self.assertEqual(listing.status, SwapListing.STATUS_PENDING)
        # other offering on the same listing declined, unrelated listing untouched
        self.assertEqual(SwapThread.objects.filter(listing=listing,
                                                   status=SwapThread.STATUS_DECLINED).count(), 1)
        self.assertEqual(other.status, SwapListing.STATUS_OPEN)
        self.assertEqual(len(mail.outbox), 1)  # accept email to bob only
        self.assertIn('swap accepted', mail.outbox[0].subject.lower())

    def test_complete_swap(self):
        listing = self._listing(self.alice)
        thread = SwapThread.objects.create(listing=listing, initiator=self.bob,
                                           status=SwapThread.STATUS_ACCEPTED)
        listing.status = SwapListing.STATUS_PENDING
        listing.save()
        self.login(self.alice)
        self.client.post(reverse('swap:thread-complete', kwargs={'pk': thread.pk}))
        thread.refresh_from_db()
        listing.refresh_from_db()
        self.assertEqual(thread.status, SwapThread.STATUS_COMPLETED)
        self.assertEqual(listing.status, SwapListing.STATUS_COMPLETED)

    def test_decline_offer(self):
        listing = self._listing(self.alice)
        thread = SwapThread.objects.create(listing=listing, initiator=self.bob)
        self.login(self.alice)
        self.client.post(reverse('swap:thread-decline', kwargs={'pk': thread.pk}))
        thread.refresh_from_db()
        self.assertEqual(thread.status, SwapThread.STATUS_DECLINED)
        self.assertIn('swap declined', mail.outbox[0].subject.lower())

    def test_thread_messaging_and_unread_read(self):
        listing = self._listing(self.alice)
        thread = SwapThread.objects.create(listing=listing, initiator=self.bob)
        SwapMessage.objects.create(thread=thread, sender=self.bob, body='hey alice')
        self.login(self.alice)
        # Reading the thread marks bob's message read
        self.client.get(reverse('swap:thread', kwargs={'pk': thread.pk}))
        self.assertTrue(
            SwapMessage.objects.filter(thread=thread, sender=self.bob, read_at__isnull=False).exists()
        )
        # Sending back notifies bob
        self.client.post(reverse('swap:thread', kwargs={'pk': thread.pk}), {'body': 'hey bob'})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('new message', mail.outbox[0].subject.lower())

    def test_poster_only_actions(self):
        listing = self._listing(self.alice)
        thread = SwapThread.objects.create(listing=listing, initiator=self.bob)
        self.login(self.bob)  # not the poster
        self.client.post(reverse('swap:thread-accept', kwargs={'pk': thread.pk}))
        thread.refresh_from_db()
        self.assertEqual(thread.status, SwapThread.STATUS_OPEN)

    # ── expiry & gating ─────────────────────────────────────────────────────

    def test_expired_open_listing_pruned_from_board(self):
        listing = self._listing(self.alice)
        listing.expires_at = timezone.now() - timedelta(days=1)
        listing.save()
        self.login(self.bob)
        resp = self.client.get(reverse('swap:board'))
        self.assertNotContains(resp, 'Tomato')

    def test_disabled_board(self):
        settings_row = SiteSettings.load()
        settings_row.swap_enabled = False
        settings_row.save(update_fields=['swap_enabled'])
        self.login(self.alice)
        resp = self.client.get(reverse('swap:board'))
        self.assertContains(resp, 'taking a nap')

class FreeListingTests(TestCase):
    """The 'just take it, no trade needed' path (2026-09-09) -- the founding
    use case for the whole board (Farmer John's extra tomatoes), previously
    unbuildable: every listing implied a trade."""

    def setUp(self):
        SiteSettings.load()
        self.alice = User.objects.create_user('alice', 'alice@example.com', 'pass')
        self.bob = User.objects.create_user('bob', 'bob@example.com', 'pass')
        self.tomato = make_crop('Tomato')
        self.expires = timezone.now() + timedelta(days=7)

    def _listing(self, **kw):
        defaults = dict(member=self.alice, crop=self.tomato, listing_type=SwapListing.TYPE_EXTRA,
                        expires_at=self.expires)
        defaults.update(kw)
        return SwapListing.objects.create(**defaults)

    def test_is_free_defaults_to_false(self):
        """Every listing made before this feature existed must stay a normal
        barter listing, not silently become free."""
        listing = self._listing()
        self.assertFalse(listing.is_free)

    def test_free_listing_shows_free_badge_on_the_board(self):
        self._listing(is_free=True)
        self.client.force_login(self.bob)
        resp = self.client.get(reverse('swap:board'))
        self.assertContains(resp, 'Free')

    def test_barter_listing_does_not_show_free_badge(self):
        listing = self._listing(is_free=False)
        self.client.force_login(self.bob)
        resp = self.client.get(reverse('swap:board'))
        self.assertContains(resp, listing.get_listing_type_display())
        self.assertNotContains(resp, '🎁')

    def test_free_listing_hides_the_accepts_trade_line(self):
        cucumber = make_crop('Cucumber', emoji='🥒')
        listing = self._listing(is_free=True)
        listing.accepts.add(cucumber)
        self.client.force_login(self.bob)
        resp = self.client.get(listing.get_absolute_url())
        self.assertNotContains(resp, 'Open to:')

    def test_barter_listing_shows_the_accepts_trade_line(self):
        cucumber = make_crop('Cucumber', emoji='🥒')
        listing = self._listing(is_free=False)
        listing.accepts.add(cucumber)
        self.client.force_login(self.bob)
        resp = self.client.get(listing.get_absolute_url())
        self.assertContains(resp, 'Open to:')

    def test_free_listing_claim_copy_does_not_ask_what_you_offer(self):
        """A free listing must not ask 'what would you trade for it?' --
        that's the barter form's copy, wrong for something given away."""
        listing = self._listing(is_free=True)
        self.client.force_login(self.bob)
        resp = self.client.get(listing.get_absolute_url())
        self.assertContains(resp, "I'll take it")
        self.assertNotContains(resp, 'What would you trade for it')

    def test_barter_listing_claim_copy_asks_for_an_offer(self):
        listing = self._listing(is_free=False)
        self.client.force_login(self.bob)
        resp = self.client.get(listing.get_absolute_url())
        self.assertContains(resp, 'Send offer')

    def test_new_listing_form_saves_is_free(self):
        self.client.force_login(self.alice)
        resp = self.client.post(reverse('swap:new'), {
            'listing_type': SwapListing.TYPE_EXTRA,
            'crop': self.tomato.pk,
            'is_free': 'on',
            'unit_label': 'lb',
            'area': 'SE Portland',
        })
        listing = SwapListing.objects.filter(member=self.alice).latest('created_at')
        self.assertTrue(listing.is_free)
        self.assertEqual(resp.status_code, 302)

    def test_new_listing_form_defaults_to_barter_when_box_unchecked(self):
        self.client.force_login(self.alice)
        self.client.post(reverse('swap:new'), {
            'listing_type': SwapListing.TYPE_EXTRA,
            'crop': self.tomato.pk,
            'unit_label': 'lb',
            'area': 'SE Portland',
        })
        listing = SwapListing.objects.filter(member=self.alice).latest('created_at')
        self.assertFalse(listing.is_free)
