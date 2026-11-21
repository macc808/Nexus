from django import forms

from .models import Profile

MAX_AVATAR_SIZE = 10 * 1024 * 1024


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ['bio', 'avatar_url', 'avatar', 'cover_url']

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        if avatar and avatar.size > MAX_AVATAR_SIZE:
            raise forms.ValidationError('Avatar files must be 10 MB or smaller.')
        return avatar
