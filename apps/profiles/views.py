from django.contrib.auth import get_user_model
from django.shortcuts import render

from apps.posts.models import Post

User = get_user_model()


def profile_view(request, username):
    user = User.objects.get(username=username)
    posts = Post.objects.filter(author=user).select_related('author')
    return render(request, 'profile.html', {'profile_user': user, 'posts': posts})
