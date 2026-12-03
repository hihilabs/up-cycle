import json

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from shop.models import Order

from . import mailer
from .forms import EmailForm, CodeForm, FinishSetupForm, ProfileForm, community_is_gated
from .models import LoginCode, MemberInvite, MemberProfile, PushSubscription

User = get_user_model()


SESSION_PENDING_EMAIL  = 'pending_email'
SESSION_VERIFIED_EMAIL = 'verified_email'


def _create_member(username, email, garden_name, area, invite_code):
    # get_or_create on email, not User(...).save() unconditionally: verify_view
    # only routes here when NO user has this email at that moment, but nothing
    # stops a double form-submit (two tabs, a slow network retry) from racing
    # two finish_setup POSTs for the same email through at once. User.email has
    # no DB-level uniqueness, and login is now `email__iexact=...).first()`, so
    # a second row with the same email would make login silently nondeterministic
    # -- which of two accounts you land in depends on primary-key order. Reusing
    # the existing row on a race is the correct outcome here (same person,
    # same email), not a rejected 'try again'.
    user, created = User.objects.get_or_create(email=email, defaults={'username': username})
    if created:
        user.set_unusable_password()
        user.save()  # signal creates the bare MemberProfile

    invited_by = None
    if invite_code:
        invite = MemberInvite.objects.filter(code__iexact=invite_code, revoked=False).first()
        if invite:
            invited_by = invite.member
            MemberInvite.objects.filter(pk=invite.pk).update(used=invite.used + 1)

    MemberProfile.objects.filter(user=user).update(
        garden_name=garden_name, area=area, invited_by=invited_by,
    )
    return user


def login_view(request):
    """Step 1: enter your email address."""
    if request.user.is_authenticated:
        return redirect('account-dashboard')

    if request.method == 'POST':
        form = EmailForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            if LoginCode.recently_sent(email):
                messages.info(request, 'A code was just sent — check your email.')
            else:
                code_obj = LoginCode.issue(email)
                mailer.send_login_code(email, code_obj.code)
            request.session[SESSION_PENDING_EMAIL] = email
            return redirect('account-verify')
    else:
        form = EmailForm()
    return render(request, 'accounts/login.html', {'form': form})


def verify_view(request):
    """Step 2: enter the code we emailed you."""
    email = request.session.get(SESSION_PENDING_EMAIL)
    if not email:
        return redirect('account-login')

    if request.method == 'POST':
        form = CodeForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data['code']
            match = LoginCode.objects.filter(email=email, code=code, used_at__isnull=True).first()
            if match and match.is_valid:
                match.used_at = timezone.now()
                match.save(update_fields=['used_at'])
                request.session.pop(SESSION_PENDING_EMAIL, None)

                user = User.objects.filter(email__iexact=email).first()
                if user:
                    login(request, user)
                    return redirect(request.GET.get('next') or 'swap:board')

                request.session[SESSION_VERIFIED_EMAIL] = email
                return redirect('account-finish-setup')
            messages.error(request, "That code didn't match — try again.")
    else:
        form = CodeForm()
    return render(request, 'accounts/verify.html', {'form': form, 'email': email})


def resend_code_view(request):
    email = request.session.get(SESSION_PENDING_EMAIL)
    if email and not LoginCode.recently_sent(email):
        code_obj = LoginCode.issue(email)
        mailer.send_login_code(email, code_obj.code)
        messages.success(request, 'Sent a new code.')
    return redirect('account-verify')


def finish_setup_view(request):
    """One-time step for a brand-new email address: pick a display name, and
    an invite code if the community is gated."""
    email = request.session.get(SESSION_VERIFIED_EMAIL)
    if not email:
        return redirect('account-login')

    if request.method == 'POST':
        form = FinishSetupForm(request.POST)
        if form.is_valid():
            user = _create_member(
                username=form.cleaned_data['username'],
                email=email,
                garden_name=form.cleaned_data['garden_name'],
                area=form.cleaned_data['area'],
                invite_code=form.cleaned_data['invite_code'],
            )
            request.session.pop(SESSION_VERIFIED_EMAIL, None)
            login(request, user)
            messages.success(request, f'Welcome to Seedling Society, {user.username}!')
            return redirect('swap:board')
    else:
        form = FinishSetupForm(invite_code=request.GET.get('invite', '').strip())
    return render(request, 'accounts/finish_setup.html',
                  {'form': form, 'email': email, 'gated': community_is_gated()})


def logout_view(request):
    logout(request)
    return redirect('shop')


@login_required(login_url='/account/login/')
@require_POST
def push_subscribe_view(request):
    try:
        data = json.loads(request.body)
        keys = data['keys']
        PushSubscription.objects.update_or_create(
            endpoint=data['endpoint'],
            defaults={'user': request.user, 'p256dh': keys['p256dh'], 'auth': keys['auth']},
        )
        return JsonResponse({'ok': True})
    except (KeyError, ValueError):
        return JsonResponse({'ok': False}, status=400)


@login_required(login_url='/account/login/')
def dashboard_view(request):
    orders = Order.objects.filter(email=request.user.email).order_by('-created_at')
    return render(request, 'accounts/dashboard.html', {
        'orders': orders,
        'user': request.user,
    })


@login_required(login_url='/account/login/')
def profile_view(request):
    profile = MemberProfile.get(request.user)
    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated.')
            return redirect('account-profile')
    else:
        form = ProfileForm(instance=profile, initial={
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
            'email': request.user.email,
        })
    return render(request, 'accounts/profile.html', {'form': form})


@login_required(login_url='/account/login/')
def invite_view(request):
    """A member's personal invite code + link to share, and who they invited."""
    profile = MemberProfile.get(request.user)
    if request.method == 'POST' and request.POST.get('action') == 'rotate':
        MemberInvite.for_member(profile, rotate=True)
        messages.success(request, 'New invite code generated.')
        return redirect('account-invite')

    invite = MemberInvite.for_member(profile)
    link = request.build_absolute_uri(
        reverse('account-login') + '?' + urlencode({'invite': invite.code}))
    return render(request, 'accounts/invite.html', {
        'invite': invite,
        'invite_link': link,
        'invitees': profile.invites.order_by('created_at'),
    })
