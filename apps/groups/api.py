import json
from json import JSONDecodeError

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from apps.posts.api import _post_queryset, _require_user, serialize_post
from apps.posts.forms import PostForm

from .models import Group, GroupMember

User = get_user_model()


def _read_json(request):
    try:
        data = json.loads(request.body)
    except (JSONDecodeError, UnicodeDecodeError):
        return None, JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)
    if not isinstance(data, dict):
        return None, JsonResponse({'error': 'Request body must be a JSON object.'}, status=400)
    return data, None


def _membership(group, user):
    if not user.is_authenticated:
        return None
    return GroupMember.objects.filter(group=group, user=user).first()


def _is_admin(group, user):
    membership = _membership(group, user)
    return bool(
        membership
        and (
            membership.role == GroupMember.Role.ADMIN
            or group.owner_id == user.pk
        )
    )


def _serialize_group(group, viewer):
    membership = _membership(group, viewer)
    return {
        'id': group.pk,
        'name': group.name,
        'slug': group.slug,
        'description': group.description,
        'owner': group.owner.username,
        'viewer_username': viewer.username if viewer.is_authenticated else '',
        'member_count': (
            group.member_count
            if hasattr(group, 'member_count')
            else group.memberships.count()
        ),
        'is_member': membership is not None,
        'is_admin': bool(
            membership
            and (
                membership.role == GroupMember.Role.ADMIN
                or group.owner_id == viewer.pk
            )
        ),
        'created_at': group.created_at.isoformat(),
    }


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def groups_api(request):
    auth_error = _require_user(request)
    if auth_error:
        return auth_error

    if request.method == 'GET':
        groups = Group.objects.select_related('owner').annotate(
            member_count=Count('memberships', distinct=True),
        )
        return JsonResponse({
            'groups': [_serialize_group(group, request.user) for group in groups],
        })

    data, error = _read_json(request)
    if error:
        return error
    name = data.get('name')
    description = data.get('description', '')
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        return JsonResponse({'error': 'Group name must be between 1 and 80 characters.'}, status=400)
    if not isinstance(description, str) or len(description) > 1000:
        return JsonResponse({'error': 'Description must be 1000 characters or fewer.'}, status=400)

    with transaction.atomic():
        group = Group.objects.create(
            name=name.strip(),
            description=description.strip(),
            owner=request.user,
        )
        GroupMember.objects.create(
            group=group,
            user=request.user,
            role=GroupMember.Role.ADMIN,
        )
    return JsonResponse({'group': _serialize_group(group, request.user)}, status=201)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'PATCH', 'DELETE'])
def group_detail_api(request, slug):
    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    group = get_object_or_404(Group.objects.select_related('owner'), slug=slug)

    if request.method == 'GET':
        members = (
            group.memberships.select_related('user')
            if _membership(group, request.user)
            else GroupMember.objects.none()
        )
        return JsonResponse({
            'group': _serialize_group(group, request.user),
            'members': [
                {
                    'username': member.user.username,
                    'role': member.role,
                    'is_owner': member.user_id == group.owner_id,
                }
                for member in members
            ],
        })

    if group.owner_id != request.user.pk:
        return JsonResponse({'error': 'Only the group owner can change group settings.'}, status=403)
    if request.method == 'DELETE':
        group.delete()
        return JsonResponse({'deleted': True})

    data, error = _read_json(request)
    if error:
        return error
    name = data.get('name', group.name)
    description = data.get('description', group.description)
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        return JsonResponse({'error': 'Group name must be between 1 and 80 characters.'}, status=400)
    if not isinstance(description, str) or len(description) > 1000:
        return JsonResponse({'error': 'Description must be 1000 characters or fewer.'}, status=400)
    group.name = name.strip()
    group.description = description.strip()
    group.save(update_fields=['name', 'description'])
    return JsonResponse({'group': _serialize_group(group, request.user)})


@api_view(['POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['POST'])
def group_membership_api(request, slug):
    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    group = get_object_or_404(Group, slug=slug)
    data, error = _read_json(request)
    if error:
        return error
    action = data.get('action')
    if not isinstance(action, str):
        return JsonResponse({'error': 'A valid action is required.'}, status=400)
    membership = _membership(group, request.user)

    if action == 'join':
        GroupMember.objects.get_or_create(group=group, user=request.user)
    elif action == 'leave':
        if group.owner_id == request.user.pk:
            return JsonResponse({'error': 'The group owner cannot leave without transferring ownership.'}, status=400)
        if membership:
            membership.delete()
    elif action == 'remove':
        if not _is_admin(group, request.user):
            return JsonResponse({'error': 'Only group admins can remove members.'}, status=403)
        username = data.get('username')
        if not isinstance(username, str) or not username:
            return JsonResponse({'error': 'A member username is required.'}, status=400)
        target = User.objects.filter(username=username).first()
        if target is None:
            return JsonResponse({'error': 'Member not found.'}, status=404)
        if target.pk == group.owner_id:
            return JsonResponse({'error': 'The group owner cannot be removed.'}, status=400)
        if (
            membership
            and membership.role == GroupMember.Role.ADMIN
            and request.user.pk != group.owner_id
        ):
            return JsonResponse({'error': 'Only the owner can remove group admins.'}, status=403)
        GroupMember.objects.filter(group=group, user=target).delete()
    elif action in {'promote', 'demote'}:
        if group.owner_id != request.user.pk:
            return JsonResponse({'error': 'Only the group owner can change admin roles.'}, status=403)
        username = data.get('username')
        if not isinstance(username, str) or not username:
            return JsonResponse({'error': 'A member username is required.'}, status=400)
        target = User.objects.filter(username=username).first()
        if target is None:
            return JsonResponse({'error': 'Member not found.'}, status=404)
        target_membership = GroupMember.objects.filter(group=group, user=target).first()
        if target_membership is None:
            return JsonResponse({'error': 'The user is not a group member.'}, status=404)
        if target.pk == group.owner_id:
            return JsonResponse({'error': 'The group owner role cannot be changed.'}, status=400)
        target_membership.role = (
            GroupMember.Role.ADMIN
            if action == 'promote'
            else GroupMember.Role.MEMBER
        )
        target_membership.save(update_fields=['role'])
    else:
        return JsonResponse({'error': 'Action must be join, leave, remove, promote or demote.'}, status=400)

    return JsonResponse({'group': _serialize_group(group, request.user)})


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def group_posts_api(request, slug):
    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    group = get_object_or_404(Group, slug=slug)
    if not _membership(group, request.user):
        return JsonResponse({'error': 'Join this community to view its posts.'}, status=403)

    if request.method == 'GET':
        posts = _post_queryset(request.user).filter(group=group).select_related('author')
        return JsonResponse({'posts': [serialize_post(post) for post in posts[:100]]})

    if request.content_type.startswith('multipart/form-data'):
        data, files = request.POST, request.FILES
    elif request.content_type == 'application/json':
        data, error = _read_json(request)
        if error:
            return error
        files = None
    else:
        return JsonResponse({'error': 'Send post data as JSON or multipart form data.'}, status=415)

    form = PostForm(data, files)
    if not form.is_valid():
        return JsonResponse({'errors': form.errors.get_json_data()}, status=400)
    post = form.save(commit=False)
    post.author = request.user
    post.group = group
    post.save()
    return JsonResponse(
        {'post': serialize_post(_post_queryset(request.user).get(pk=post.pk))},
        status=201,
    )


@api_view(['DELETE'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['DELETE'])
def group_post_detail_api(request, slug, post_id):
    auth_error = _require_user(request)
    if auth_error:
        return auth_error
    group = get_object_or_404(Group, slug=slug)
    post = get_object_or_404(group.posts, pk=post_id)
    if not _membership(group, request.user):
        return JsonResponse({'error': 'Join this community to view its posts.'}, status=403)
    if post.author_id != request.user.pk and not _is_admin(group, request.user):
        return JsonResponse({'error': 'Only the author or a group admin can remove this post.'}, status=403)
    post.delete()
    return JsonResponse({'deleted': True})
