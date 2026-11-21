from django import forms

from .models import Post

MAX_IMAGE_SIZE = 10 * 1024 * 1024


class PostForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = ['post_type', 'text', 'media_url', 'link_url', 'image']
        widgets = {
            'text': forms.Textarea(
                attrs={
                    'rows': 4,
                    'placeholder': 'Share something with your community...',
                    'class': 'post-input',
                }
            ),
            'media_url': forms.URLInput(attrs={'placeholder': 'https://...'}),
            'link_url': forms.URLInput(attrs={'placeholder': 'https://...'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        post_type = cleaned_data.get('post_type')
        text = cleaned_data.get('text', '').strip()
        media_url = cleaned_data.get('media_url')
        link_url = cleaned_data.get('link_url')
        image = cleaned_data.get('image')

        if post_type == Post.Type.STATUS and not text:
            self.add_error('text', 'Write something before publishing.')
        elif post_type == Post.Type.IMAGE and not (image or media_url):
            self.add_error('image', 'Upload an image or provide an image URL.')
        elif post_type == Post.Type.VIDEO and not media_url:
            self.add_error('media_url', 'Add a URL for this video post.')
        elif post_type == Post.Type.LINK and not link_url:
            self.add_error('link_url', 'Add a URL for this link post.')

        return cleaned_data

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if image and image.size > MAX_IMAGE_SIZE:
            raise forms.ValidationError('Image files must be 10 MB or smaller.')
        return image
