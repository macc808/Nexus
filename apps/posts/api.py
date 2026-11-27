import json
import mimetypes
from json import JSONDecodeError

from django.db.models import Count, Exists, OuterRef, Value
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from apps.groups.models import GroupMember
from apps.profiles.models import Follow, FriendRequest

from .forms import PostForm
from .models import Post, PostComment, PostLike

def _post_queryset(viewer):
    queryset = Post.objects.select_related(
        'author',
        'group',
        'repost_of',
        'repost_of__author',
        'repost_of__group',
    ).annotate(
        like_count=Count('likes', distinct=True),
        comment_count=Count('comments', distinct=True),
    )
    if viewer.is_authenticated:
        liked_posts = PostLike.objects.filter(post=OuterRef('pk'), user=viewer)
        return queryset.annotate(liked_by_viewer=Exists(liked_posts))
    return queryset.annotate(liked_by_viewer=Value(False))


def serialize_post(post):
    original = post.repost_of
    return {
        'id': post.pk,
        'author': post.author.username,
        'title': post.title,
        'post_type': post.post_type,
        'text': post.text,
        'media_url': (
            reverse('post_image_api', args=[post.pk])
            if post.image
            else post.media_url
        ),
        'link_url': post.link_url,
        'group': post.group.slug if post.group_id else None,
        'created_at': post.created_at.isoformat(),
        'like_count': post.like_count,
        'comment_count': post.comment_count,
        'liked_by_viewer': post.liked_by_viewer,
        'repost_of': (
            {
                'id': original.pk,
                'author': original.author.username,
                'title': original.title,
                'post_type': original.post_type,
                'text': original.text,
                'media_url': (
                    reverse('post_image_api', args=[original.pk])
                    if original.image
                    else original.media_url
                ),
                'link_url': original.link_url,
                'group': original.group.slug if original.group_id else None,
            }
            if original
            else None
        ),
    }


def _read_json(request):
    try:
        data = json.loads(request.body)
    except (JSONDecodeError, UnicodeDecodeError):
        return None, JsonResponse(
            {'error': 'Request body must be valid JSON.'},
            status=400,
        )
    if not isinstance(data, dict):
        return None, JsonResponse(
            {'error': 'Request body must be a JSON object.'},
            status=400,
        )
    return data, None


def _require_user(request):
    if request.user.is_authenticated:
        return None
    return JsonResponse({'error': 'Authentication required.'}, status=401)


def _can_view_post(user, post):
    if post.group_id is None:
        return True
    return (
        user.is_authenticated
        and post.group.memberships.filter(user=user).exists()
    )


def _can_manage_post(user, post):
    if post.author_id == user.pk:
        return True
    return bool(
        post.group_id
        and (
            post.group.owner_id == user.pk
            or GroupMember.objects.filter(
                group_id=post.group_id,
                user=user,
                role=GroupMember.Role.ADMIN,
            ).exists()
        )
    )


@api_view(['GET'])
@permission_classes([AllowAny])
@require_http_methods(['GET'])
def post_image_api(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if not _can_view_post(request.user, post):
        return JsonResponse({'error': 'Join the community to access this image.'}, status=403)
    if not post.image:
        return JsonResponse({'error': 'Post image not found.'}, status=404)
    content_type = mimetypes.guess_type(post.image.name)[0] or 'application/octet-stream'
    response = FileResponse(
        post.image.open('rb'),
        content_type=content_type,
    )
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def posts_api(request):
    if request.method == 'GET':
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'Authentication required.'}, status=401)

        friend_requests = FriendRequest.objects.filter(
            status=FriendRequest.Status.ACCEPTED,
        )
        friend_ids = set(
            friend_requests.filter(sender=request.user).values_list(
                'receiver_id',
                flat=True,
            )
        ) | set(
            friend_requests.filter(receiver=request.user).values_list(
                'sender_id',
                flat=True,
            )
        )
        followed_ids = Follow.objects.filter(
            follower=request.user,
        ).values_list('followed_id', flat=True)
        author_ids = friend_ids | set(followed_ids) | {request.user.pk}
        posts = _post_queryset(request.user).filter(
            author_id__in=author_ids,
            group__isnull=True,
        ).order_by('-created_at', '-pk')[:100]
        recommendations = (
            _post_queryset(request.user)
            .filter(group__isnull=True)
            .exclude(author_id__in=author_ids)
            .order_by('-like_count', '-comment_count', '-created_at', '-pk')[:10]
        )
        return JsonResponse({
            'posts': [serialize_post(post) for post in posts],
            'recommendations': [
                serialize_post(post) for post in recommendations
            ],
            'username': request.user.username,
            'is_admin': request.user.is_staff,
            'friend_requests': [
                {'username': friend_request.sender.username}
                for friend_request in FriendRequest.objects.filter(
                    receiver=request.user,
                    status=FriendRequest.Status.PENDING,
                ).select_related('sender')
            ],
        })

    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    if request.content_type == 'application/json':
        data, error = _read_json(request)
        if error:
            return error
        files = None
    elif request.content_type.startswith('multipart/form-data'):
        data = request.POST
        files = request.FILES
    else:
        return JsonResponse(
            {'error': 'Send post data as JSON or multipart form data.'},
            status=415,
        )

    form = PostForm(data, files)
    if not form.is_valid():
        return JsonResponse({'errors': form.errors.get_json_data()}, status=400)
    post = form.save(commit=False)
    post.author = request.user
    post.save()
    return JsonResponse(
        {'post': serialize_post(_post_queryset(request.user).get(pk=post.pk))},
        status=201,
    )


@api_view(['PATCH', 'DELETE'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['PATCH', 'DELETE'])
def post_detail_api(request, post_id):
    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    post = get_object_or_404(Post.objects.select_related('group'), pk=post_id)
    if not _can_view_post(request.user, post):
        return JsonResponse(
            {'error': 'Join the community to access this post.'},
            status=403,
        )
    if not _can_manage_post(request.user, post):
        return JsonResponse(
            {'error': 'Only the author or a community admin can manage this post.'},
            status=403,
        )

    if request.method == 'DELETE':
        if post.image:
            post.image.delete(save=False)
        post.delete()
        return JsonResponse({'deleted': True})

    if request.content_type == 'application/json':
        data, error = _read_json(request)
        if error:
            return error
        files = None
        allowed_fields = {'title', 'text'}
    elif request.content_type.startswith('multipart/form-data'):
        data = request.POST.dict()
        files = request.FILES
        allowed_fields = {'title', 'text'}
        if set(files) - {'image'}:
            return JsonResponse(
                {'error': 'One or more uploaded fields are not allowed.'},
                status=400,
            )
    else:
        return JsonResponse(
            {'error': 'Send post changes as JSON or multipart form data.'},
            status=415,
        )
    if data.keys() - allowed_fields:
        return JsonResponse(
            {'error': 'One or more post fields cannot be changed.'},
            status=400,
        )

    form_data = {'title': post.title, 'text': post.text}
    form_data.update(data)
    form = PostForm(form_data, files, instance=post)
    if not form.is_valid():
        return JsonResponse({'errors': form.errors.get_json_data()}, status=400)

    previous_image = post.image.name if post.image else ''
    uploaded_image = files.get('image') if files else None
    updated_post = form.save()
    if uploaded_image and previous_image and previous_image != updated_post.image.name:
        updated_post.image.storage.delete(previous_image)
    return JsonResponse({
        'post': serialize_post(_post_queryset(request.user).get(pk=updated_post.pk)),
    })


@api_view(['POST', 'DELETE'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['POST', 'DELETE'])
def post_like_api(request, post_id):
    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    post = get_object_or_404(Post, pk=post_id)
    if not _can_view_post(request.user, post):
        return JsonResponse({'error': 'Join the community to access this post.'}, status=403)

    if request.method == 'POST':
        PostLike.objects.get_or_create(post=post, user=request.user)
    else:
        PostLike.objects.filter(post=post, user=request.user).delete()

    return JsonResponse({
        'like_count': post.likes.count(),
        'liked_by_viewer': request.method == 'POST',
    })


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def post_comments_api(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if not _can_view_post(request.user, post):
        return JsonResponse({'error': 'Join the community to access this post.'}, status=403)
    if request.method == 'GET':
        comments = post.comments.select_related('author')
        return JsonResponse({
            'comments': [
                {
                    'id': comment.pk,
                    'author': comment.author.username,
                    'text': comment.text,
                    'created_at': comment.created_at.isoformat(),
                }
                for comment in comments
            ],
            'is_authenticated': request.user.is_authenticated,
        })

    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    data, error = _read_json(request)
    if error:
        return error
    text = data.get('text')
    if not isinstance(text, str) or not text.strip():
        return JsonResponse({'error': 'Comment cannot be empty.'}, status=400)
    if len(text.strip()) > 2000:
        return JsonResponse({'error': 'Comment must be 2000 characters or fewer.'}, status=400)

    comment = PostComment.objects.create(
        post=post,
        author=request.user,
        text=text.strip(),
    )
    return JsonResponse(
        {
            'comment': {
                'id': comment.pk,
                'author': comment.author.username,
                'text': comment.text,
                'created_at': comment.created_at.isoformat(),
            },
        },
        status=201,
    )


@api_view(['POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['POST'])
def post_repost_api(request, post_id):
    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    post = get_object_or_404(Post, pk=post_id)
    if not _can_view_post(request.user, post):
        return JsonResponse({'error': 'Join the community to access this post.'}, status=403)
    original = post.repost_of or post
    if original.group_id is not None:
        return JsonResponse({'error': 'Community posts cannot be reposted outside their group.'}, status=400)
    if original.author_id == request.user.pk:
        return JsonResponse({'error': 'You cannot repost your own post.'}, status=400)

    data, error = _read_json(request)
    if error:
        return error
    text = data.get('text', '')
    if not isinstance(text, str):
        return JsonResponse({'error': 'Repost text must be a string.'}, status=400)
    repost, created = Post.objects.get_or_create(
        author=request.user,
        repost_of=original,
        defaults={'text': text.strip(), 'post_type': Post.Type.STATUS},
    )
    if not created:
        return JsonResponse({'error': 'You have already reposted this post.'}, status=409)

    return JsonResponse(
        {'post': serialize_post(_post_queryset(request.user).get(pk=repost.pk))},
        status=201,
    )
