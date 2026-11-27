from django import forms

from .models import Conversation

MAX_GROUP_AVATAR_SIZE = 10 * 1024 * 1024


class ConversationSettingsForm(forms.ModelForm):
    class Meta:
        model = Conversation
        fields = ['name', 'avatar']

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if not name:
            raise forms.ValidationError('Group name cannot be empty.')
        return name

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        if avatar and avatar.size > MAX_GROUP_AVATAR_SIZE:
            raise forms.ValidationError('Group photos must be 10 MB or smaller.')
        return avatar
