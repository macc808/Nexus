from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db.models import Count
from django.shortcuts import redirect, render

from apps.posts.forms import PostForm
from apps.posts.models import Post
from apps.profiles.models import Follow, FriendRequest


@login_required(login_url='login')
def home(request):
    form = PostForm()
    friend_requests = FriendRequest.objects.filter(
        status=FriendRequest.Status.ACCEPTED,
    )
    friend_ids = set(
        friend_requests.filter(sender=request.user).values_list('receiver_id', flat=True)
    ) | set(
        friend_requests.filter(receiver=request.user).values_list('sender_id', flat=True)
    )
    followed_ids = set(
        Follow.objects.filter(follower=request.user).values_list('followed_id', flat=True)
    )
    author_ids = friend_ids | followed_ids | {request.user.pk}
    posts = Post.objects.filter(
        author_id__in=author_ids,
        group__isnull=True,
    ).select_related('author')[:10]
    recommendations = (
        Post.objects.filter(group__isnull=True)
        .exclude(author_id__in=author_ids)
        .annotate(
            like_count=Count('likes', distinct=True),
            comment_count=Count('comments', distinct=True),
        )
        .select_related('author')
        .order_by('-like_count', '-comment_count', '-created_at')[:10]
    )

    if request.method == 'POST':
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            return redirect('home')

    return render(
        request,
        'home.html',
        {
            'user': request.user,
            'form': form,
            'posts': posts,
            'recommendations': recommendations,
        },
    )


def login_view(request):
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect('home')
    else:
        form = AuthenticationForm()

    return render(request, 'login.html', {'form': form})


def register_view(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Account created successfully.')
            return redirect('home')
    else:
        form = UserCreationForm()

    return render(request, 'register.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('login')
