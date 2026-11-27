from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db.models import Count
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from apps.posts.forms import PostForm
from apps.posts.models import Post
from apps.profiles.models import Follow, FriendRequest


def frontend_app(request):
    index_path = settings.FRONTEND_BUILD_DIR / 'index.html'
    if not index_path.is_file():
        raise Http404('React build not found. Build frontend before deployment.')
    return FileResponse(index_path.open('rb'), content_type='text/html')


def _safe_next_url(request):
    next_url = request.POST.get('next') or request.GET.get('next', '')
    if not next_url:
        return ''
    allowed_hosts = {request.get_host()}
    allowed_hosts.update(
        urlsplit(origin).netloc
        for origin in settings.CSRF_TRUSTED_ORIGINS
    )
    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts=allowed_hosts,
        require_https=request.is_secure(),
    ):
        return next_url
    return ''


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
            return redirect('legacy_home')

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
    next_url = _safe_next_url(request)
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect(next_url or 'home')
    else:
        form = AuthenticationForm()

    return render(
        request,
        'login.html',
        {'form': form, 'next_url': next_url},
    )


def register_view(request):
    next_url = _safe_next_url(request)
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Account created successfully.')
            return redirect(next_url or 'home')
    else:
        form = UserCreationForm()

    return render(
        request,
        'register.html',
        {'form': form, 'next_url': next_url},
    )


def logout_view(request):
    next_url = _safe_next_url(request)
    logout(request)
    return redirect(next_url or 'login')
