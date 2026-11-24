import json
from json import JSONDecodeError

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from apps.posts.api import _post_queryset, serialize_post
from apps.posts.models import Post
from .forms import ProfileForm
from .models import Follow, FriendRequest, Profile

User = get_user_model()


def profile_view(request, username):
    user = get_object_or_404(User, username=username)
    profile, _ = Profile.objects.get_or_create(user=user)
    posts = Post.objects.filter(
        author=user,
        group__isnull=True,
    ).select_related('author')
    accepted_requests = FriendRequest.objects.filter(
        status=FriendRequest.Status.ACCEPTED,
    )
    friend_ids = set(
        accepted_requests.filter(sender=user).values_list('receiver_id', flat=True)
    ) | set(
        accepted_requests.filter(receiver=user).values_list('sender_id', flat=True)
    )
    friends = User.objects.filter(pk__in=friend_ids)
    followers = User.objects.filter(
        pk__in=Follow.objects.filter(followed=user).values_list('follower_id', flat=True)
    )
    following = User.objects.filter(
        pk__in=Follow.objects.filter(follower=user).values_list('followed_id', flat=True)
    )
    return render(
        request,
        'profile.html',
        {
            'profile_user': user,
            'profile': profile,
            'posts': posts,
            'friends': friends,
            'followers': followers,
            'following': following,
        },
    )


def _profile_data(user, profile, viewer):
    posts = list(_post_queryset(viewer).filter(author=user, group__isnull=True))
    accepted_requests = FriendRequest.objects.filter(
        status=FriendRequest.Status.ACCEPTED,
    )
    friend_ids = set(
        accepted_requests.filter(sender=user).values_list('receiver_id', flat=True)
    ) | set(
        accepted_requests.filter(receiver=user).values_list('sender_id', flat=True)
    )
    friend_ids.discard(user.pk)
    friends = list(
        User.objects.filter(pk__in=friend_ids).values('username')
    )
    followers = list(
        Follow.objects.filter(followed=user)
        .select_related('follower')
        .values('follower__username')
    )
    following = list(
        Follow.objects.filter(follower=user)
        .select_related('followed')
        .values('followed__username')
    )
    return {
        'profile': {
            'username': user.username,
            'email': (
                user.email
                if viewer.is_authenticated and viewer.pk == user.pk
                else ''
            ),
            'date_joined': user.date_joined.isoformat(),
            'bio': profile.bio,
            'avatar_url': profile.avatar.url if profile.avatar else profile.avatar_url,
            'cover_url': profile.cover_url,
        },
        'posts': [serialize_post(post) for post in posts],
        'friends': [friend['username'] for friend in friends],
        'followers': [item['follower__username'] for item in followers],
        'following': [item['followed__username'] for item in following],
        'activity': [
            {'type': 'joined', 'created_at': user.date_joined.isoformat()},
            *[
                {
                    'type': 'post',
                    'text': post.text,
                    'created_at': post.created_at.isoformat(),
                }
                for post in posts
            ],
        ],
        'is_owner': False,
    }


def _profile_response(request, user):
    profile, _ = Profile.objects.get_or_create(user=user)
    data = _profile_data(user, profile, request.user)
    data['is_owner'] = request.user.is_authenticated and request.user.pk == user.pk
    data['viewer_authenticated'] = request.user.is_authenticated
    data['is_following'] = (
        request.user.is_authenticated
        and Follow.objects.filter(follower=request.user, followed=user).exists()
    )
    data['friend_request_status'] = None
    data['incoming_request'] = None
    if request.user.is_authenticated and request.user.pk != user.pk:
        accepted_request = FriendRequest.objects.filter(
            status=FriendRequest.Status.ACCEPTED,
        ).filter(
            (Q(sender=request.user, receiver=user))
            | Q(sender=user, receiver=request.user)
        ).exists()
        request_record = FriendRequest.objects.filter(
            sender=request.user,
            receiver=user,
        ).first()
        reverse_request = FriendRequest.objects.filter(
            sender=user,
            receiver=request.user,
            status=FriendRequest.Status.PENDING,
        ).first()
        if accepted_request:
            data['friend_request_status'] = FriendRequest.Status.ACCEPTED
        else:
            data['friend_request_status'] = (
                request_record.status if request_record else None
            )
        data['incoming_request'] = reverse_request.pk if reverse_request else None
    return JsonResponse(data)


@api_view(['GET', 'PATCH', 'POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'PATCH', 'POST'])
def profile_api(request, username):
    user = User.objects.filter(username=username).first()
    if user is None:
        return JsonResponse({'error': 'Profile not found.'}, status=404)
    profile, _ = Profile.objects.get_or_create(user=user)

    if request.method == 'GET':
        return _profile_response(request, user)

    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    if request.user.pk != user.pk:
        return JsonResponse({'error': 'You can only edit your own profile.'}, status=403)

    submitted_files = None
    if request.method == 'PATCH' and request.content_type == 'application/json':
        try:
            submitted_data = json.loads(request.body)
        except (JSONDecodeError, UnicodeDecodeError):
            return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)
        if not isinstance(submitted_data, dict):
            return JsonResponse({'error': 'Request body must be a JSON object.'}, status=400)
        allowed_fields = {'bio', 'avatar_url', 'cover_url'}
    elif (
        request.method == 'POST'
        and request.content_type.startswith('multipart/form-data')
    ):
        submitted_data = request.POST.dict()
        submitted_files = request.FILES
        allowed_fields = {'bio', 'avatar_url', 'cover_url'}
        if set(submitted_files) - {'avatar'}:
            return JsonResponse({'error': 'One or more uploaded fields are not allowed.'}, status=400)
    else:
        return JsonResponse(
            {'error': 'Send profile data as JSON or multipart form data.'},
            status=415,
        )
    if submitted_data.keys() - allowed_fields:
        return JsonResponse({'error': 'One or more profile fields cannot be changed.'}, status=400)

    form_data = {
        'bio': profile.bio,
        'avatar_url': profile.avatar_url,
        'cover_url': profile.cover_url,
    }
    form_data.update(submitted_data)
    form = ProfileForm(form_data, submitted_files, instance=profile)
    if not form.is_valid():
        return JsonResponse({'errors': form.errors.get_json_data()}, status=400)

    form.save()
    return _profile_response(request, user)


@api_view(['POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['POST'])
def connections_api(request, username):
    target = get_object_or_404(User, username=username)
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    if request.user.pk == target.pk:
        return JsonResponse(
            {'error': 'You cannot create a connection with yourself.'},
            status=400,
        )

    try:
        data = json.loads(request.body)
    except (JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)
    if not isinstance(data, dict) or not isinstance(data.get('action'), str):
        return JsonResponse({'error': 'A valid action is required.'}, status=400)

    action = data['action']
    if action == 'follow':
        Follow.objects.get_or_create(follower=request.user, followed=target)
    elif action == 'unfollow':
        Follow.objects.filter(follower=request.user, followed=target).delete()
    elif action == 'request':
        accepted = FriendRequest.objects.filter(
            status=FriendRequest.Status.ACCEPTED,
        ).filter(
            (Q(sender=request.user, receiver=target))
            | Q(sender=target, receiver=request.user)
        ).exists()
        if accepted:
            return JsonResponse({'error': 'You are already friends.'}, status=409)

        incoming = FriendRequest.objects.filter(
            sender=target,
            receiver=request.user,
            status=FriendRequest.Status.PENDING,
        ).exists()
        if incoming:
            return JsonResponse(
                {'error': 'This user has already sent you a request. Accept it instead.'},
                status=409,
            )

        friend_request, created = FriendRequest.objects.get_or_create(
            sender=request.user,
            receiver=target,
            defaults={'status': FriendRequest.Status.PENDING},
        )
        if not created and friend_request.status == FriendRequest.Status.REJECTED:
            friend_request.status = FriendRequest.Status.PENDING
            friend_request.save(update_fields=['status', 'updated_at'])
    elif action in {'accept', 'reject'}:
        friend_request = FriendRequest.objects.filter(
            sender=target,
            receiver=request.user,
            status=FriendRequest.Status.PENDING,
        ).first()
        if friend_request is None:
            return JsonResponse(
                {'error': 'No pending friend request from this user.'},
                status=404,
            )
        friend_request.status = (
            FriendRequest.Status.ACCEPTED
            if action == 'accept'
            else FriendRequest.Status.REJECTED
        )
        friend_request.save(update_fields=['status', 'updated_at'])
    else:
        return JsonResponse({'error': 'Unsupported connection action.'}, status=400)

    return _profile_response(request, target)
