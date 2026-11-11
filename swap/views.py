from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.core.paginator import Paginator
from django.contrib import messages
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from shop.models import SiteSettings

from .models import Crop, GardenEntry, SwapListing, SwapThread, SwapMessage
from .forms import GardenEntryForm, SwapListingForm, OfferForm, ThreadMessageForm
from . import notify, social


def _swap_enabled(request):
    try:
        return SiteSettings.load().swap_enabled
    except Exception:
        return True


def _prune_expired():
    SwapListing.objects.filter(
        status=SwapListing.STATUS_OPEN, expires_at__lte=timezone.now(),
    ).update(status=SwapListing.STATUS_CLOSED)


def _badge_counts(user, threads):
    """Unread message counts per thread for a member."""
    counts = {}
    for t in threads.prefetch_related('messages'):
        unread = 0
        for m in t.messages.all():
            if m.sender_id != user.pk and m.read_at is None:
                unread += 1
        if unread:
            counts[t.pk] = unread
    return counts


def _profile_of(user):
    try:
        return user.profile
    except Exception:
        return None


def _profile_bundle(profile):
    if profile is None:
        return {'display': '', 'area': ''}
    return {
        'display': profile.garden_name or profile.user.get_full_name() or profile.user.username,
        'area': profile.area,
    }


# ── Board ────────────────────────────────────────────────────────────────────

@login_required(login_url='/account/login/')
def board(request, kind='extra'):
    if not _swap_enabled(request):
        return render(request, 'swap/disabled.html')
    _prune_expired()

    listing_type = SwapListing.TYPE_WANT if kind == 'wants' else SwapListing.TYPE_EXTRA

    qs = SwapListing.objects.filter(
        listing_type=listing_type, status=SwapListing.STATUS_OPEN,
    ).select_related('member', 'crop', 'member__profile')

    category = request.GET.get('category', '').strip()
    area = request.GET.get('area', '').strip()
    q = request.GET.get('q', '').strip()
    if category:
        qs = qs.filter(crop__category=category)
    if area:
        qs = qs.filter(area__icontains=area)
    if q:
        qs = qs.filter(Q(crop__name__icontains=q) |
                       Q(notes__icontains=q) |
                       Q(area__icontains=q))

    paginator = Paginator(qs, 40)
    page = paginator.get_page(request.GET.get('page'))
    areas = (SwapListing.objects.filter(listing_type=listing_type)
             .exclude(area='').values_list('area', flat=True).distinct().order_by('area'))

    show_crop_filter = bool(request.GET.get('crop_filter'))

    return render(request, 'swap/board.html', {
        'kind': kind,
        'listings': page,
        'areas': areas,
        'categories': Crop.CATEGORY_CHOICES,
        'current_category': category,
        'current_area': area,
        'query': q,
        'crop_filter': show_crop_filter,
        'active_tab': 'swap',
    })


def wants(request):
    return board(request, kind='wants')


# ── Listing detail ───────────────────────────────────────────────────────────

@login_required(login_url='/account/login/')
def listing_detail(request, pk, slug=None):
    if not _swap_enabled(request):
        return render(request, 'swap/disabled.html')
    listing = get_object_or_404(
        SwapListing.objects.select_related('member', 'crop', 'member__profile'),
        pk=pk,
    )

    my_threads = listing.threads.filter(initiator=request.user)
    threads_as_poster = listing.threads.filter(status__in=[
        SwapThread.STATUS_OPEN, SwapThread.STATUS_ACCEPTED,
    ]).select_related('initiator', 'initiator__profile')

    offer_form = None
    if (listing.status == SwapListing.STATUS_OPEN and
            not listing.is_expired and
            listing.member_id != request.user.pk and
            not my_threads.filter(status=SwapThread.STATUS_ACCEPTED).exists()):
        offer_form = OfferForm()
        if listing.is_free:
            # A free listing isn't a trade -- "what would you offer?" doesn't
            # apply. Same underlying message/thread mechanism either way,
            # just relabeled so the copy matches what's actually happening.
            offer_form.fields['message'].label = 'Say hi'
            offer_form.fields['message'].widget.attrs['placeholder'] = (
                "Let them know you'd like it, and when works for pickup."
            )

    return render(request, 'swap/listing_detail.html', {
        'listing': listing,
        'poster': _profile_bundle(_profile_of(listing.member)),
        'my_threads': my_threads,
        'threads_as_poster': threads_as_poster,
        'offer_form': offer_form,
        'active_tab': 'swap',
    })


@login_required(login_url='/account/login/')
def propose_swap(request, pk):
    listing = get_object_or_404(SwapListing, pk=pk)
    if (listing.member_id == request.user.pk or
            listing.status != SwapListing.STATUS_OPEN or
            listing.is_expired):
        messages.error(request, 'This listing is not open to new offers.')
        return redirect(listing)

    thread, created = SwapThread.objects.get_or_create(
        listing=listing, initiator=request.user,
        defaults={'offer_note': ''},
    )
    if created or request.method == 'POST':
        form = OfferForm(request.POST or None)
        if form.is_valid():
            thread.offer_note = form.cleaned_data['message']
            thread.last_message_at = timezone.now()
            thread.save()
            SwapMessage.objects.create(
                thread=thread, sender=request.user,
                body=form.cleaned_data['message'],
            )
            notify.notify_new_proposal(thread)
            messages.success(request, 'Offer sent — you can keep talking in your thread.')
            return redirect('swap:thread', pk=thread.pk)

    return redirect('swap:thread', pk=thread.pk)


# ── New / edit listing ───────────────────────────────────────────────────────

@login_required(login_url='/account/login/')
def new_listing(request):
    if not _swap_enabled(request):
        return render(request, 'swap/disabled.html')
    garden_entry = None
    garden_pk = request.POST.get('from_garden') or request.GET.get('from_garden', '')
    if garden_pk:
        garden_entry = GardenEntry.objects.filter(
            pk=garden_pk, member=request.user,
        ).first()
        if garden_entry is None:
            messages.error(request, 'That garden entry was not found.')
            return redirect('swap:garden')

    initial_kind = request.GET.get('kind', '')
    initial = {'from_garden': garden_entry.pk if garden_entry else ''}
    if garden_entry:
        initial['crop'] = garden_entry.crop_id
    if initial_kind in (SwapListing.TYPE_EXTRA, SwapListing.TYPE_WANT):
        initial['listing_type'] = initial_kind

    if request.method == 'POST':
        form = SwapListingForm(request.POST, request.FILES,
                               member=request.user, garden_entry=garden_entry)
        if form.is_valid():
            listing = form.save()
            try:
                social.post_listing(listing)
            except Exception:
                pass  # never block a listing on a social API hiccup
            messages.success(request, 'Posted to The Swap.')
            return redirect(listing)
    else:
        form = SwapListingForm(member=request.user, garden_entry=garden_entry,
                               initial={k: v for k, v in initial.items() if k != 'from_garden'})

    return render(request, 'swap/listing_form.html', {
        'form': form,
        'garden_entry': garden_entry,
        'is_edit': False,
        'from_garden': garden_entry.pk if garden_entry else '',
        'active_tab': 'swap',
    })


@login_required(login_url='/account/login/')
def edit_listing(request, pk):
    listing = get_object_or_404(SwapListing, pk=pk, member=request.user)
    if request.method == 'POST':
        form = SwapListingForm(request.POST, request.FILES, instance=listing,
                               member=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Listing updated.')
            return redirect(listing)
    else:
        form = SwapListingForm(instance=listing, member=request.user)
    return render(request, 'swap/listing_form.html', {
        'form': form,
        'garden_entry': listing.garden_entry,
        'is_edit': True,
        'listing': listing,
        'active_tab': 'swap',
    })


@login_required(login_url='/account/login/')
def close_listing(request, pk):
    listing = get_object_or_404(SwapListing, pk=pk, member=request.user)
    if listing.status in (SwapListing.STATUS_OPEN, SwapListing.STATUS_PENDING):
        listing.status = SwapListing.STATUS_CLOSED
        listing.save()
        messages.success(request, 'Listing closed.')
    return redirect(listing)


@login_required(login_url='/account/login/')
def reopen_listing(request, pk):
    listing = get_object_or_404(SwapListing, pk=pk, member=request.user)
    if listing.status == SwapListing.STATUS_CLOSED and not listing.is_expired:
        listing.status = SwapListing.STATUS_OPEN
        listing.save()
        messages.success(request, 'Listing reopened.')
    return redirect(listing)


# ── My swap (dashboard) ──────────────────────────────────────────────────────

@login_required(login_url='/account/login/')
def mine(request):
    _prune_expired()
    listings = SwapListing.objects.filter(member=request.user).select_related('crop')

    my_threads = SwapThread.objects.filter(initiator=request.user).select_related(
        'listing', 'listing__crop',
    )
    incoming = SwapThread.objects.filter(listing__member=request.user).exclude(
        initiator=request.user,
    ).select_related('initiator', 'listing', 'listing__crop', 'initiator__profile')

    my_counts = _badge_counts(request.user, my_threads.prefetch_related('messages'))
    in_counts = _badge_counts(request.user, incoming.prefetch_related('messages'))

    return render(request, 'swap/mine.html', {
        'listings': listings,
        'my_threads': my_threads,
        'incoming': incoming,
        'my_counts': my_counts,
        'in_counts': in_counts,
        'active_tab': 'swap',
    })


# ── My garden ────────────────────────────────────────────────────────────────

@login_required(login_url='/account/login/')
def garden(request):
    entries = request.user.garden_entries.select_related('crop')
    return render(request, 'swap/mygarden.html', {'entries': entries})


@login_required(login_url='/account/login/')
def add_garden_entry(request):
    if request.method == 'POST':
        form = GardenEntryForm(request.POST, request.FILES, member=request.user)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.member = request.user
            entry.save()
            messages.success(request, f'Added {entry.crop.name} to your garden.')
            return redirect('swap:garden')
    else:
        form = GardenEntryForm(member=request.user)
    return render(request, 'swap/garden_form.html', {
        'form': form,
        'is_edit': False,
    })


@login_required(login_url='/account/login/')
def edit_garden_entry(request, pk):
    entry = get_object_or_404(GardenEntry, pk=pk, member=request.user)
    if request.method == 'POST':
        form = GardenEntryForm(request.POST, request.FILES, instance=entry, member=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Updated your garden.')
            return redirect('swap:garden')
    else:
        form = GardenEntryForm(instance=entry, member=request.user)
    return render(request, 'swap/garden_form.html', {
        'form': form,
        'entry': entry,
        'is_edit': True,
    })


@login_required(login_url='/account/login/')
def delete_garden_entry(request, pk):
    entry = get_object_or_404(GardenEntry, pk=pk, member=request.user)
    name = entry.crop.name
    entry.delete()
    messages.success(request, f'Removed {name} from your garden.')
    return redirect('swap:garden')


# ── Threads ──────────────────────────────────────────────────────────────────

@login_required(login_url='/account/login/')
def thread_detail(request, pk):
    thread = get_object_or_404(
        SwapThread.objects
        .filter(Q(initiator=request.user) | Q(listing__member=request.user))
        .select_related('listing', 'listing__crop', 'initiator',
                        'listing__member', 'listing__member__profile')
        .distinct(),
        pk=pk,
    )

    # Mark everything from the other party as read.
    other = thread.other_party(request.user)
    thread.messages.filter(sender=other, read_at=None).update(read_at=timezone.now())

    is_poster = thread.listing.member_id == request.user.pk

    if request.method == 'POST':
        form = ThreadMessageForm(request.POST)
        if form.is_valid():
            msg = form.save(commit=False)
            msg.thread = thread
            msg.sender = request.user
            msg.save()
            thread.last_message_at = timezone.now()
            thread.save(update_fields=['last_message_at'])
            notify.notify_new_message(thread, msg, other)
            return redirect('swap:thread', pk=thread.pk)
    else:
        form = ThreadMessageForm()

    return render(request, 'swap/thread.html', {
        'thread': thread,
        'other': other,
        'is_poster': is_poster,
        # Named thread_messages, not messages — the latter would shadow
        # django.contrib.messages in the app shell's flash-message block.
        'thread_messages': thread.messages.all(),
        'form': form,
        'active_tab': 'swap',
    })


def _thread_action(request, pk, action):
    thread = get_object_or_404(
        SwapThread.objects.select_related('listing', 'initiator', 'listing__member'),
        pk=pk,
    )
    is_poster = thread.listing.member_id == request.user.pk
    if not is_poster:
        messages.error(request, 'Only the listing poster can do that.')
        return redirect('swap:thread', pk=thread.pk)

    if action == 'accept' and thread.status == SwapThread.STATUS_OPEN:
        # Close off any competing threads so the swap is finalised cleanly.
        thread.status = SwapThread.STATUS_ACCEPTED
        thread.save()
        thread.listing.status = SwapListing.STATUS_PENDING
        thread.listing.save(update_fields=['status'])
        SwapThread.objects.filter(listing=thread.listing).exclude(pk=thread.pk).exclude(
            status__in=[SwapThread.STATUS_DECLINED, SwapThread.STATUS_CANCELLED],
        ).update(status=SwapThread.STATUS_DECLINED)
        notify.notify_accepted(thread)
        messages.success(request, 'Swap accepted — coordinate in the thread.')
    elif action == 'decline' and thread.status == SwapThread.STATUS_OPEN:
        thread.status = SwapThread.STATUS_DECLINED
        thread.save()
        notify.notify_declined(thread)
        messages.success(request, 'Offer declined.')
    elif action == 'complete' and thread.status == SwapThread.STATUS_ACCEPTED:
        thread.status = SwapThread.STATUS_COMPLETED
        thread.save()
        thread.listing.status = SwapListing.STATUS_COMPLETED
        thread.listing.save(update_fields=['status'])
        notify.notify_completed(thread)
        messages.success(request, 'Swap marked complete. Nice one!')
    else:
        messages.error(request, 'That action is not available right now.')

    return redirect('swap:thread', pk=thread.pk)


@login_required(login_url='/account/login/')
def accept_thread(request, pk):
    return _thread_action(request, pk, 'accept')


@login_required(login_url='/account/login/')
def decline_thread(request, pk):
    return _thread_action(request, pk, 'decline')


@login_required(login_url='/account/login/')
def complete_thread(request, pk):
    return _thread_action(request, pk, 'complete')


@login_required(login_url='/account/login/')
def cancel_thread(request, pk):
    thread = get_object_or_404(
        SwapThread.objects.select_related('listing'), pk=pk, initiator=request.user,
    )
    if thread.status in (SwapThread.STATUS_OPEN, SwapThread.STATUS_ACCEPTED):
        thread.status = SwapThread.STATUS_CANCELLED
        thread.save()
        if not thread.listing.threads.filter(status=SwapThread.STATUS_ACCEPTED).exists():
            thread.listing.status = SwapListing.STATUS_OPEN
            thread.listing.save(update_fields=['status'])
        messages.success(request, 'Offer withdrawn.')
    return redirect('swap:thread', pk=thread.pk)