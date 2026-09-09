from django import forms
from django.core.exceptions import ValidationError

from .models import Crop, GardenEntry, SwapListing, SwapThread, SwapMessage


class CropChoiceField(forms.ChoiceField):
    """ChoiceField over the full catalog. Choices are built lazily on first
    read so the form stays importable before tables exist — makemigrations,
    system checks and tests all instantiate it."""

    def __init__(self, *args, **kwargs):
        self.current_pk = kwargs.pop('current_pk', None)
        self.posted_pk = kwargs.pop('posted_pk', None)
        kwargs.setdefault('choices', [])
        super().__init__(*args, **kwargs)
        self._lazy = True

    def _build(self):
        common = Crop.objects.filter(is_common=True).order_by('name')
        others = Crop.objects.filter(is_common=False).order_by('name')
        choices = [(c.pk, f'{c.emoji} {c.name}') for c in common]
        if others.exists():
            choices.append(('', '────────── All crops ──────────'))
            choices += [(c.pk, f'{c.emoji} {c.name}') for c in others]
        extra = {self.current_pk, self.posted_pk} - {c[0] for c in choices if c[0]}
        for pk in extra:
            try:
                c = Crop.objects.get(pk=pk)
                choices.insert(0, (c.pk, f'{c.emoji} {c.name}'))
            except Crop.DoesNotExist:
                pass
        return choices

    @property
    def choices(self):
        if self._lazy:
            self._choices = self._build()
            self._lazy = False
            self.widget.choices = self._choices
        return self._choices

    @choices.setter
    def choices(self, value):
        self._choices = value
        self._lazy = False

    def clean(self, value):
        if not value:
            raise ValidationError('Please pick a crop.')
        try:
            return Crop.objects.get(pk=value)
        except (Crop.DoesNotExist, ValueError, TypeError):
            raise ValidationError('Please pick a crop from the list.')


class GardenEntryForm(forms.ModelForm):
    class Meta:
        model = GardenEntry
        fields = ('crop', 'variety', 'season', 'status', 'notes')
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 2}),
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
                  'notes', 'accepts', 'area')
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
        self.fields['accepts'].queryset = Crop.objects.filter(is_common=True).order_by('name')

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