from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from shop.models import SiteSettings

from .models import LoginCode, MemberProfile, MemberInvite

User = get_user_model()


class SmsLoginTests(TestCase):
    """Phone -> code -> (finish setup for new members) -> signed in."""

    def setUp(self):
        self.settings = SiteSettings.load()
        self.settings.swap_invite_code = ''
        self.settings.save(update_fields=['swap_invite_code'])

    def _issue_code(self, phone):
        self.client.post(reverse('account-login'), {'phone': phone})
        return LoginCode.objects.filter(phone='+15035550100').latest('created_at')

    def test_new_phone_goes_through_finish_setup(self):
        code = self._issue_code('503 555 0100')
        resp = self.client.post(reverse('account-verify'), {'code': code.code})
        self.assertRedirects(resp, reverse('account-finish-setup'))

        resp = self.client.post(reverse('account-finish-setup'), {
            'username': 'alice', 'garden_name': 'Back Forty', 'area': 'SE Portland',
            'invite_code': '',
        })
        self.assertRedirects(resp, reverse('swap:board'))
        user = User.objects.get(username='alice')
        self.assertEqual(user.profile.phone, '+15035550100')
        self.assertEqual(user.profile.area, 'SE Portland')
        self.assertTrue('_auth_user_id' in self.client.session)

    def test_known_phone_skips_finish_setup(self):
        user = User.objects.create_user('bob')
        user.set_unusable_password()
        user.save()
        MemberProfile.objects.filter(user=user).update(phone='+15035550100')

        code = self._issue_code('503 555 0100')
        resp = self.client.post(reverse('account-verify'), {'code': code.code})
        self.assertRedirects(resp, reverse('swap:board'))
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_wrong_code_rejected(self):
        self._issue_code('503 555 0100')
        resp = self.client.post(reverse('account-verify'), {'code': '000000'})
        self.assertContains(resp, "try again")
        self.assertFalse('_auth_user_id' in self.client.session)

    def test_code_is_one_time_use(self):
        code = self._issue_code('503 555 0100')
        self.client.post(reverse('account-verify'), {'code': code.code})
        code.refresh_from_db()
        self.assertIsNotNone(code.used_at)

        # a fresh client re-attempting the now-used code must be rejected
        other_client = self.client_class()
        session = other_client.session
        session['pending_phone'] = '+15035550100'
        session.save()
        resp = other_client.post(reverse('account-verify'), {'code': code.code})
        self.assertContains(resp, "try again")
        self.assertFalse('_auth_user_id' in other_client.session)

    def test_invite_gating_enforced_for_new_members(self):
        self.settings.swap_invite_code = 'GROW-TOGETHER'
        self.settings.save(update_fields=['swap_invite_code'])
        code = self._issue_code('503 555 0100')
        self.client.post(reverse('account-verify'), {'code': code.code})
        resp = self.client.post(reverse('account-finish-setup'), {
            'username': 'carol', 'invite_code': 'WRONG',
        })
        self.assertContains(resp, 'not valid')
        self.assertFalse(User.objects.filter(username='carol').exists())


class InviteTests(TestCase):
    def setUp(self):
        SiteSettings.load()
        self.inviter = User.objects.create_user('dana')
        self.inviter.set_unusable_password()
        self.inviter.save()
        self.invite = MemberInvite.for_member(self.inviter.profile)

    def test_member_invite_view_shows_link_and_rotate(self):
        self.client.force_login(self.inviter)
        resp = self.client.get(reverse('account-invite'))
        self.assertContains(resp, self.invite.code)
        old = self.invite.code
        self.client.post(reverse('account-invite'), {'action': 'rotate'})
        self.invite.refresh_from_db()
        self.assertNotEqual(self.invite.code, old)
