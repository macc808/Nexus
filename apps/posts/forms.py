from django import forms

from .models import Post

MAX_IMAGE_SIZE = 10 * 1024 * 1024


class PostForm(forms.ModelForm):
    title = forms.CharField(
        max_length=300,
        widget=forms.TextInput(attrs={'placeholder': 'Title', 'class': 'post-title-input'}),
    )

    class Meta:
        model = Post
        fields = ['title', 'text', 'image']
        widgets = {
            'text': forms.Textarea(
                attrs={
                    'rows': 6,
                    'placeholder': 'Body text (optional)',
                    'class': 'post-input',
                }
            ),
            'image': forms.ClearableFileInput(
                attrs={'accept': 'image/*', 'class': 'image-upload-input'}
            ),
        }

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if image and image.size > MAX_IMAGE_SIZE:
            raise forms.ValidationError('Image files must be 10 MB or smaller.')
        return image
