from django import forms
from django.core.exceptions import ValidationError

from .models import Crop, GardenEntry, SwapListing, SwapThread, SwapMessage


class CropChoiceField(forms.ChoiceField):
    """ChoiceField over the full catalog.

    Choices are passed to ChoiceField as a CALLABLE. Django wraps that in a
    CallableChoiceIterator and assigns it to both the field and the widget, so
    it is evaluated lazily at render time -- the form stays importable before
    the tables exist (makemigrations, checks, tests).

    This previously used a custom `choices` property whose setter never
    propagated to `self.widget.choices`. Django renders a <select> from the
    WIDGET's choices, so unless something happened to read `field.choices`
    first the widget kept the empty list it was built with and the dropdown
    rendered with zero <option> elements, while `accepts` -- an ordinary
    field -- rendered all of its crops.
    """

    def __init__(self, *args, **kwargs):
        self.current_pk = kwargs.pop('current_pk', None)
        self.posted_pk = kwargs.pop('posted_pk', None)
        kwargs.setdefault('choices', self._build)
        # Not required on its own: a member may instead type a crop that isn't
        # in the catalog yet. SwapListingForm.clean() enforces that one of the
        # two is present.
        kwargs.setdefault('required', False)
        super().__init__(*args, **kwargs)

    def _build(self):
        common = Crop.objects.filter(is_common=True).order_by('name')
        others = Crop.objects.filter(is_common=False).order_by('name')
        choices = [('', 'Choose a crop…')]
        choices += [(c.pk, f'{c.emoji} {c.name}') for c in common]
        if others.exists():
            choices.append((None, '────────── All crops ──────────'))
            choices += [(c.pk, f'{c.emoji} {c.name}') for c in others]
        known = {c[0] for c in choices if c[0]}
        for pk in {self.current_pk, self.posted_pk} - known:
            if pk is None:
                continue
            try:
                c = Crop.objects.get(pk=pk)
                choices.insert(1, (c.pk, f'{c.emoji} {c.name}'))
            except Crop.DoesNotExist:
                pass
        return choices

    def clean(self, value):
        if not value:
            return None
        try:
            return Crop.objects.get(pk=value)
        except (Crop.DoesNotExist, ValueError, TypeError):
            raise ValidationError('Please pick a crop from the list.')


class GardenEntryForm(forms.ModelForm):
    class Meta:
        model = GardenEntry
        fields = ('crop', 'variety', 'season', 'status', 'notes', 'photo')
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 2}),
            # capture=environment opens the camera straight away on a phone,
            # matching the listing form.
            'photo': forms.ClearableFileInput(
                attrs={'accept': 'image/*', 'capture': 'environment'}),
        }

    def __init__(self, *args, **kwargs):
        self.member = kwargs.pop('member', None)
        super().__init__(*args, **kwargs)
        self.fields['crop'].queryset = Crop.objects.filter(is_common=True).order_by('name')

    def clean(self):
        cleaned = super().clean()
        if not self.member:
            return cleaned
        crop = cleaned.get('crop')
        variety = cleaned.get('variety', '').strip()
        existing = GardenEntry.objects.filter(member=self.member, crop=crop, variety=variety)
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise ValidationError('You already have this crop in your garden.')
        return cleaned


class SwapListingForm(forms.ModelForm):
    crop = CropChoiceField(label='Crop')
    # Growers plant things the seeded catalog never anticipated. Rather than
    # dead-ending them, let them type it: the crop is added to the catalog and
    # is then available to everyone from the "All crops" group onwards.
    new_crop = forms.CharField(
        label='Not on the list? Type it here',
        required=False, max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Rhubarb', 'autocomplete': 'off'}))

    class Meta:
        model = SwapListing
        # expires_at is deliberately not a form field — SwapListing.save()
        # already fills a sensible default (7 days for extras, 30 for
        # wants) when it's blank, so asking the member to pick a datetime
        # just to post a listing would be needless friction.
        # photo and is_free lead -- what it looks like and whether it costs
        # anything are what someone decides in the first two seconds of
        # looking at a listing, so they're first here too, matching the
        # reordered template.
        fields = ('photo', 'is_free', 'listing_type', 'crop', 'quantity', 'unit_label',
                  'condition', 'notes', 'accepts', 'area')
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3}),
            'accepts': forms.SelectMultiple(attrs={'size': 6}),
            # capture=environment opens the camera directly on a phone instead
            # of the OS's generic "choose a file" sheet -- accept=image/* also
            # keeps a desktop file picker from offering non-image junk.
            'photo': forms.ClearableFileInput(attrs={'accept': 'image/*', 'capture': 'environment'}),
            'is_free': forms.CheckboxInput(),
        }

    def __init__(self, *args, **kwargs):
        self.member = kwargs.pop('member', None)
        self.garden_entry = kwargs.pop('garden_entry', None)
        self.current_crop = None
        if kwargs.get('instance'):
            self.current_crop = kwargs['instance'].crop_id
        self.posted_crop = None
        if kwargs.get('data'):
            try:
                self.posted_crop = int(kwargs['data'].get('crop', ''))
            except (TypeError, ValueError):
                self.posted_crop = None
        super().__init__(*args, **kwargs)
        self.fields['crop'] = CropChoiceField(
            label='Crop',
            current_pk=self.current_crop,
            posted_pk=self.posted_crop,
        )
        self.order_fields(['photo', 'is_free', 'listing_type', 'crop', 'new_crop',
                           'quantity', 'unit_label', 'condition', 'notes',
                           'accepts', 'area'])
        # A blank first option, so "no condition given" stays the default rather
        # than a member accidentally shipping a 5-star claim they never made.
        self.fields['condition'].required = False
        self.fields['condition'].choices = [('', 'Not saying / not relevant')] + list(
            SwapListing.CONDITION_CHOICES)
        self.fields['accepts'].queryset = Crop.objects.filter(is_common=True).order_by('name')

    def clean(self):
        """A member must either pick a crop or type a new one. A typed crop is
        matched case-insensitively against the catalog first so the list does
        not fill up with 'Rhubarb' / 'rhubarb' duplicates; anything genuinely
        new is created as a non-common crop, which puts it under 'All crops'
        for everyone without crowding the common list."""
        cleaned = super().clean()
        typed = (cleaned.get('new_crop') or '').strip()

        if typed:
            existing = Crop.objects.filter(name__iexact=typed).first()
            if existing:
                cleaned['crop'] = existing
            else:
                cleaned['crop'] = Crop.objects.create(
                    name=typed[:100], category='other', is_common=False)
            self.errors.pop('crop', None)
        elif not cleaned.get('crop'):
            self.add_error(
                'crop', 'Pick a crop from the list, or type one in the box below.')
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.member = self.member
        obj.crop = self.cleaned_data.get('crop')
        if self.garden_entry and not obj.garden_entry_id:
            obj.garden_entry = self.garden_entry
        if not obj.area and self.member:
            profile = getattr(self.member, 'profile', None)
            if profile and profile.area:
                obj.area = profile.area
        if commit:
            obj.save()
            self.save_m2m()
        return obj


class OfferForm(forms.Form):
    message = forms.CharField(
        label='Offer a trade',
        max_length=2000,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': "What would you trade for it? e.g. 'Two jars of my tomato passata,"
                           " or some zucchini — I've got way too many.'",
        }),
    )


class ThreadMessageForm(forms.ModelForm):
    class Meta:
        model = SwapMessage
        fields = ('body',)
        widgets = {
            'body': forms.Textarea(attrs={
                'rows': 2,
                'placeholder': 'Hi! Where should we meet up?',
            }),
        }