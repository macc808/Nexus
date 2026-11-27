import json
import logging
import mimetypes
from json import JSONDecodeError
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from apps.profiles.models import Profile

from .forms import ConversationSettingsForm
from .models import (
    ChatParticipant,
    Conversation,
    Message,
    MessageHidden,
    MessageReaction,
)

User = get_user_model()
logger = logging.getLogger(__name__)
MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = {
    '.7z', '.avi', '.csv', '.doc', '.docx', '.gif', '.jpeg', '.jpg',
    '.m4v', '.mkv', '.mov', '.mp3', '.mp4', '.pdf', '.png', '.ppt',
    '.pptx', '.txt', '.webm', '.webp', '.xls', '.xlsx', '.zip',
}


def _read_json(request):
    try:
        data = json.loads(request.body)
    except (JSONDecodeError, UnicodeDecodeError):
        return None, JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)
    if not isinstance(data, dict):
        return None, JsonResponse({'error': 'Request body must be a JSON object.'}, status=400)
    return data, None


def _serialize_message(message, viewer=None):
    reactions = {}
    for reaction in message.reactions.all():
        reaction_data = reactions.setdefault(
            reaction.emoji,
            {
                'emoji': reaction.emoji,
                'count': 0,
                'reacted_by_viewer': False,
                'users': [],
            },
        )
        reaction_data['count'] += 1
        reaction_data['users'].append(reaction.user.username)
        if viewer and reaction.user_id == viewer.pk:
            reaction_data['reacted_by_viewer'] = True

    reply_to = None
    if message.reply_to_id and message.reply_to:
        hidden_reply = (
            viewer
            and message.reply_to.hidden_for.filter(user=viewer).exists()
        )
        if not hidden_reply:
            reply_to = {
                'id': message.reply_to_id,
                'sender': message.reply_to.sender.username,
                'text': message.reply_to.text,
                'attachment_name': message.reply_to.attachment_name,
                'gif_url': message.reply_to.gif_url,
            }

    return {
        'id': message.pk,
        'sender': message.sender.username,
        'text': message.text,
        'gif_url': message.gif_url,
        'attachment_url': (
            reverse(
                'chat_attachment_api',
                args=[message.conversation_id, message.pk],
            )
            if message.attachment
            else ''
        ),
        'attachment_name': message.attachment_name,
        'attachment_type': message.attachment_type,
        'forwarded_from': message.forwarded_from,
        'reply_to': reply_to,
        'edited_at': message.edited_at.isoformat() if message.edited_at else None,
        'reactions': list(reactions.values()),
        'created_at': message.created_at.isoformat(),
    }


def _profile_avatar_url(profile):
    if profile is None:
        return ''
    return profile.avatar.url if profile.avatar else profile.avatar_url


def _shared_content_counts(conversation, viewer):
    visible_messages = conversation.messages.exclude(hidden_for__user=viewer)
    return visible_messages.aggregate(
        photos=Count('pk', filter=Q(attachment_type__startswith='image/')),
        videos=Count('pk', filter=Q(attachment_type__startswith='video/')),
        files=Count(
            'pk',
            filter=(
                Q(attachment__gt='')
                & ~Q(attachment_type__startswith='image/')
                & ~Q(attachment_type__startswith='video/')
            ),
        ),
        gifs=Count('pk', filter=Q(gif_url__gt='')),
    )


def _message_queryset(conversation, viewer):
    return (
        Message.objects.filter(conversation=conversation)
        .exclude(hidden_for__user=viewer)
        .select_related('sender', 'reply_to', 'reply_to__sender')
        .prefetch_related('reactions__user')
    )


def _valid_giphy_gif_url(value):
    if not isinstance(value, str) or len(value) > 500:
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    hostname = parsed.hostname.lower() if parsed.hostname else ''
    return (
        parsed.scheme == 'https'
        and (hostname == 'giphy.com' or hostname.endswith('.giphy.com'))
        and parsed.netloc.lower() == hostname
        and parsed.path.lower().endswith('.gif')
    )


def _broadcast_chat_event(conversation, payload):
    async_to_sync(get_channel_layer().group_send)(
        f'chat_{conversation.pk}',
        {'type': 'chat_event', 'payload': payload},
    )


@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET'])
def chat_attachment_api(request, conversation_id, message_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not _user_can_access(conversation, request.user):
        return JsonResponse({'error': 'You are not a participant in this conversation.'}, status=403)
    message = get_object_or_404(
        Message.objects.filter(conversation=conversation).exclude(attachment=''),
        pk=message_id,
    )
    response = FileResponse(
        message.attachment.open('rb'),
        as_attachment=not (
            message.attachment_type.startswith('image/')
            or message.attachment_type.startswith('video/')
        ),
        filename=message.attachment_name,
        content_type=message.attachment_type or 'application/octet-stream',
    )
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def _serialize_conversation(conversation, viewer, profiles=None):
    other_user = None
    if conversation.kind == Conversation.Kind.DIRECT:
        other_user = next(
            (
                participant
                for participant in conversation.participants.all()
                if participant.pk != viewer.pk
            ),
            None,
        )
        participants = [other_user.username] if other_user else []
    else:
        participants = list(
            conversation.participants.exclude(pk=viewer.pk).values_list(
                'username',
                flat=True,
            )
        )
    avatar_url = conversation.avatar.url if conversation.avatar else ''
    if other_user:
        profile = (
            profiles.get(other_user.pk)
            if profiles is not None
            else Profile.objects.filter(user_id=other_user.pk).first()
        )
        avatar_url = _profile_avatar_url(profile)
    last_message = (
        conversation.messages.exclude(hidden_for__user=viewer)
        .select_related('sender')
        .order_by('-created_at', '-pk')
        .first()
    )
    membership = conversation.memberships.filter(user=viewer).first()
    unread_messages = (
        conversation.messages.exclude(sender=viewer)
        .exclude(hidden_for__user=viewer)
    )
    if membership and membership.last_read_at:
        unread_messages = unread_messages.filter(
            created_at__gt=membership.last_read_at,
        )
    unread_count = unread_messages.count() if membership else 0
    return {
        'id': conversation.pk,
        'kind': conversation.kind,
        'name': conversation.name or ', '.join(participants),
        'avatar_url': avatar_url,
        'participants': participants,
        'last_message': (
            _serialize_message(last_message, viewer) if last_message else None
        ),
        'unread_count': unread_count,
        'is_muted': membership.is_muted if membership else False,
        'updated_at': conversation.updated_at.isoformat(),
    }


def _user_can_access(conversation, user):
    return ChatParticipant.objects.filter(conversation=conversation, user=user).exists()


def _serialize_direct_chat_info(conversation, viewer):
    other_user = conversation.participants.exclude(pk=viewer.pk).first()
    profile = (
        Profile.objects.filter(user_id=other_user.pk).first()
        if other_user
        else None
    )
    membership = conversation.memberships.filter(user=viewer).first()
    return {
        'id': conversation.pk,
        'kind': conversation.kind,
        'name': other_user.username if other_user else conversation.name,
        'username': other_user.username if other_user else '',
        'avatar_url': _profile_avatar_url(profile),
        'member_count': conversation.memberships.count(),
        'is_muted': membership.is_muted if membership else False,
        'shared_content': _shared_content_counts(conversation, viewer),
    }


def _serialize_group_settings(conversation, viewer):
    memberships = list(
        conversation.memberships.select_related('user').order_by('joined_at')
    )
    viewer_membership = next(
        (membership for membership in memberships if membership.user_id == viewer.pk),
        None,
    )
    profiles = {
        profile.user_id: profile
        for profile in Profile.objects.filter(
            user_id__in=[membership.user_id for membership in memberships],
        )
    }
    return {
        'id': conversation.pk,
        'name': conversation.name,
        'avatar_url': conversation.avatar.url if conversation.avatar else '',
        'member_count': len(memberships),
        'is_muted': viewer_membership.is_muted if viewer_membership else False,
        'shared_content': _shared_content_counts(conversation, viewer),
        'members': [
            {
                'id': membership.user_id,
                'username': membership.user.username,
                'avatar_url': _profile_avatar_url(
                    profiles.get(membership.user_id),
                ),
                'is_viewer': membership.user_id == viewer.pk,
            }
            for membership in memberships
        ],
    }


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def conversations_api(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    if request.method == 'GET':
        conversations = list(
            Conversation.objects.filter(memberships__user=request.user)
            .distinct()
            .prefetch_related('participants')
            .order_by('-updated_at', '-pk')[:100]
        )
        direct_user_ids = {
            user.pk
            for conversation in conversations
            if conversation.kind == Conversation.Kind.DIRECT
            for user in conversation.participants.all()
            if user.pk != request.user.pk
        }
        profiles = {
            profile.user_id: profile
            for profile in Profile.objects.filter(user_id__in=direct_user_ids)
        }
        return JsonResponse({
            'conversations': [
                _serialize_conversation(conversation, request.user, profiles)
                for conversation in conversations
            ],
            'username': request.user.username,
        })

    data, error = _read_json(request)
    if error:
        return error
    kind = data.get('kind')
    if kind == Conversation.Kind.DIRECT:
        username = data.get('username')
        if not isinstance(username, str) or not username.strip():
            return JsonResponse({'error': 'A username is required.'}, status=400)
        other_user = User.objects.filter(username=username, is_active=True).first()
        if other_user is None:
            return JsonResponse({'error': 'User not found.'}, status=404)
        if other_user.pk == request.user.pk:
            return JsonResponse({'error': 'You cannot start a conversation with yourself.'}, status=400)
        low_id, high_id = sorted((request.user.pk, other_user.pk))
        direct_key = f'{low_id}:{high_id}'
        try:
            with transaction.atomic():
                conversation, created = Conversation.objects.get_or_create(
                    direct_key=direct_key,
                    defaults={'kind': Conversation.Kind.DIRECT},
                )
                if created:
                    ChatParticipant.objects.bulk_create([
                        ChatParticipant(conversation=conversation, user=request.user),
                        ChatParticipant(conversation=conversation, user=other_user),
                    ])
        except IntegrityError:
            conversation = Conversation.objects.get(direct_key=direct_key)
    elif kind == Conversation.Kind.GROUP:
        name = data.get('name', '')
        usernames = data.get('participants')
        if not isinstance(name, str) or len(name.strip()) > 100:
            return JsonResponse(
                {'error': 'Group chat name must be a string of at most 100 characters.'},
                status=400,
            )
        if (
            not isinstance(usernames, list)
            or not all(isinstance(username, str) for username in usernames)
        ):
            return JsonResponse({'error': 'Participants must be a list of usernames.'}, status=400)
        if request.user.username in usernames:
            return JsonResponse(
                {'error': 'You cannot add yourself as a group participant.'},
                status=400,
            )
        participant_ids = set(
            User.objects.filter(username__in=usernames, is_active=True)
            .values_list('pk', flat=True)
        )
        requested_users = set(usernames)
        found_users = set(
            User.objects.filter(username__in=requested_users, is_active=True)
            .values_list('username', flat=True)
        )
        if found_users != requested_users:
            return JsonResponse({'error': 'One or more participants were not found.'}, status=400)
        participant_ids.add(request.user.pk)
        if len(participant_ids) < 2:
            return JsonResponse(
                {'error': 'A group chat needs at least one other participant.'},
                status=400,
            )
        if len(participant_ids) > 20:
            return JsonResponse({'error': 'A group chat can have at most 20 participants.'}, status=400)
        participant_usernames = list(
            User.objects.filter(pk__in=participant_ids)
            .exclude(pk=request.user.pk)
            .order_by('username')
            .values_list('username', flat=True)
        )
        group_name = name.strip() or ', '.join(
            f'@{username}' for username in participant_usernames[:3]
        )
        if len(participant_usernames) > 3:
            group_name += f' +{len(participant_usernames) - 3}'
        with transaction.atomic():
            conversation = Conversation.objects.create(
                kind=Conversation.Kind.GROUP,
                name=group_name[:100],
            )
            ChatParticipant.objects.bulk_create([
                ChatParticipant(conversation=conversation, user_id=user_id)
                for user_id in participant_ids
            ])
    else:
        return JsonResponse({'error': 'Conversation kind must be direct or group.'}, status=400)

    return JsonResponse(
        {'conversation': _serialize_conversation(conversation, request.user)},
        status=201,
    )


@api_view(['GET', 'PATCH', 'POST', 'DELETE'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'PATCH', 'POST', 'DELETE'])
def conversation_settings_api(request, conversation_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not _user_can_access(conversation, request.user):
        return JsonResponse(
            {'error': 'You are not a participant in this conversation.'},
            status=403,
        )

    if request.method == 'GET':
        if conversation.kind == Conversation.Kind.DIRECT:
            return JsonResponse({
                'chat': _serialize_direct_chat_info(conversation, request.user),
            })
        return JsonResponse({
            'group': _serialize_group_settings(conversation, request.user),
        })

    if conversation.kind == Conversation.Kind.DIRECT:
        if request.method != 'PATCH':
            return JsonResponse(
                {'error': 'This operation is not available for a direct chat.'},
                status=405,
            )
        data, error = _read_json(request)
        if error:
            return error
        if set(data) != {'muted'} or not isinstance(data['muted'], bool):
            return JsonResponse(
                {'error': 'Only a boolean mute setting can be changed here.'},
                status=400,
            )
        membership = ChatParticipant.objects.get(
            conversation=conversation,
            user=request.user,
        )
        membership.is_muted = data['muted']
        membership.save(update_fields=['is_muted'])
        return JsonResponse({
            'chat': _serialize_direct_chat_info(conversation, request.user),
        })

    if request.method == 'PATCH':
        if request.content_type.startswith('multipart/form-data'):
            submitted_data = request.POST.dict()
            submitted_files = request.FILES
            if set(submitted_files) - {'avatar'}:
                return JsonResponse(
                    {'error': 'Only a group photo can be uploaded here.'},
                    status=400,
                )
            mute_value = None
        elif request.content_type == 'application/json':
            submitted_data, error = _read_json(request)
            if error:
                return error
            submitted_files = None
            if submitted_data.keys() - {'name', 'muted'}:
                return JsonResponse(
                    {'error': 'Only the group name and mute setting can be changed.'},
                    status=400,
                )
            if (
                'name' in submitted_data
                and not isinstance(submitted_data['name'], str)
            ):
                return JsonResponse({'error': 'Group name must be text.'}, status=400)
            has_mute_value = 'muted' in submitted_data
            mute_value = submitted_data.pop('muted', None)
            if has_mute_value and not isinstance(mute_value, bool):
                return JsonResponse({'error': 'Mute setting must be a boolean.'}, status=400)
        else:
            return JsonResponse(
                {'error': 'Send group settings as JSON or multipart form data.'},
                status=415,
            )

        if (
            request.content_type.startswith('multipart/form-data')
            and submitted_data.keys() - {'name'}
        ):
            return JsonResponse(
                {'error': 'Only the group name can be changed here.'},
                status=400,
            )
        has_group_details = bool(submitted_data or request.FILES)
        if not has_group_details and mute_value is None:
            return JsonResponse({'error': 'No group settings were provided.'}, status=400)

        if has_group_details:
            form_data = {'name': conversation.name}
            form_data.update(submitted_data)
            form = ConversationSettingsForm(
                form_data,
                submitted_files,
                instance=conversation,
            )
            if not form.is_valid():
                return JsonResponse({'errors': form.errors.get_json_data()}, status=400)
            conversation = form.save()
        if mute_value is not None:
            membership = ChatParticipant.objects.get(
                conversation=conversation,
                user=request.user,
            )
            membership.is_muted = mute_value
            membership.save(update_fields=['is_muted'])
        return JsonResponse({
            'group': _serialize_group_settings(conversation, request.user),
        })

    if request.method == 'POST':
        data, error = _read_json(request)
        if error:
            return error
        if data.keys() - {'participants'}:
            return JsonResponse(
                {'error': 'Only participants can be added here.'},
                status=400,
            )
        usernames = data.get('participants')
        if (
            not isinstance(usernames, list)
            or not usernames
            or not all(isinstance(username, str) and username for username in usernames)
        ):
            return JsonResponse(
                {'error': 'Select at least one valid username to add.'},
                status=400,
            )
        if request.user.username in usernames:
            return JsonResponse(
                {'error': 'You are already a member of this group.'},
                status=400,
            )
        requested_users = set(usernames)
        users = list(
            User.objects.filter(username__in=requested_users, is_active=True)
        )
        if {user.username for user in users} != requested_users:
            return JsonResponse(
                {'error': 'One or more users could not be found.'},
                status=400,
            )

        with transaction.atomic():
            conversation = Conversation.objects.select_for_update().get(
                pk=conversation.pk,
            )
            existing_ids = set(
                conversation.memberships.values_list('user_id', flat=True)
            )
            new_users = [user for user in users if user.pk not in existing_ids]
            if not new_users:
                return JsonResponse(
                    {'error': 'Those users are already in this group.'},
                    status=400,
                )
            if len(existing_ids) + len(new_users) > 20:
                return JsonResponse(
                    {'error': 'A group chat can have at most 20 participants.'},
                    status=400,
                )
            ChatParticipant.objects.bulk_create(
                [
                    ChatParticipant(conversation=conversation, user=user)
                    for user in new_users
                ],
                ignore_conflicts=True,
            )
            conversation.updated_at = timezone.now()
            conversation.save(update_fields=['updated_at'])

        return JsonResponse({
            'group': _serialize_group_settings(conversation, request.user),
        })

    with transaction.atomic():
        ChatParticipant.objects.filter(
            conversation=conversation,
            user=request.user,
        ).delete()
        if not conversation.memberships.exists():
            conversation.delete()
    return JsonResponse({'left': True})


@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET'])
def chat_user_search_api(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    query = request.GET.get('q', '').strip()
    if query.startswith('@'):
        query = query[1:]
    if not query:
        return JsonResponse({'users': []})
    if len(query) > 150:
        return JsonResponse({'error': 'Username search is too long.'}, status=400)

    users = (
        User.objects.filter(is_active=True, username__istartswith=query)
        .exclude(pk=request.user.pk)
        .order_by('username')[:10]
    )
    users = list(users)
    profiles = {
        profile.user_id: profile
        for profile in Profile.objects.filter(
            user_id__in=[user.pk for user in users],
        )
    }
    results = []
    for user in users:
        results.append({
            'id': user.pk,
            'username': user.username,
            'avatar_url': _profile_avatar_url(profiles.get(user.pk)),
        })

    return JsonResponse({
        'users': results,
    })


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def conversation_messages_api(request, conversation_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not _user_can_access(conversation, request.user):
        return JsonResponse({'error': 'You are not a participant in this conversation.'}, status=403)

    if request.method == 'GET':
        membership = ChatParticipant.objects.get(
            conversation=conversation,
            user=request.user,
        )
        unread_messages = (
            conversation.messages.exclude(sender=request.user)
            .exclude(hidden_for__user=request.user)
        )
        if membership.last_read_at:
            unread_messages = unread_messages.filter(
                created_at__gt=membership.last_read_at,
            )
        if unread_messages.exists():
            membership.last_read_at = timezone.now()
            membership.save(update_fields=['last_read_at'])
        messages = list(
            _message_queryset(conversation, request.user)
            .order_by('-created_at', '-pk')[:100]
        )
        messages.reverse()
        return JsonResponse({
            'messages': [
                _serialize_message(message, request.user)
                for message in messages
            ],
        })

    if request.content_type.startswith('multipart/form-data'):
        text = request.POST.get('text', '')
        attachment = request.FILES.get('attachment')
        gif_url = request.POST.get('gif_url', '')
        reply_to_id = request.POST.get('reply_to')
        if set(request.FILES) - {'attachment'}:
            return JsonResponse({'error': 'Only one attachment is allowed.'}, status=400)
    elif request.content_type == 'application/json':
        data, error = _read_json(request)
        if error:
            return error
        text = data.get('text', '')
        attachment = None
        gif_url = data.get('gif_url', '')
        reply_to_id = data.get('reply_to')
    else:
        return JsonResponse({'error': 'Send a message as JSON or multipart form data.'}, status=415)

    if not isinstance(text, str) or len(text) > 5000:
        return JsonResponse({'error': 'Message text must be 5000 characters or fewer.'}, status=400)
    text = text.strip()
    if gif_url is None:
        gif_url = ''
    if not isinstance(gif_url, str):
        return JsonResponse({'error': 'Choose a GIF from the GIF picker.'}, status=400)
    if attachment:
        extension = '.' + attachment.name.rsplit('.', 1)[-1].lower() if '.' in attachment.name else ''
        if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
            return JsonResponse({'error': 'This file type is not supported.'}, status=400)
        if attachment.size > MAX_ATTACHMENT_SIZE:
            return JsonResponse({'error': 'Attachments must be 25 MB or smaller.'}, status=400)
    if gif_url and not _valid_giphy_gif_url(gif_url):
        return JsonResponse({'error': 'Choose a GIF from the GIPHY picker.'}, status=400)
    if attachment and gif_url:
        return JsonResponse({'error': 'Attach a file or choose a GIF, not both.'}, status=400)
    if not text and not attachment and not gif_url:
        return JsonResponse({'error': 'Write a message, attach a file, or choose a GIF.'}, status=400)

    reply_to = None
    if reply_to_id:
        if isinstance(reply_to_id, bool):
            return JsonResponse({'error': 'Reply target must be a message in this chat.'}, status=400)
        try:
            reply_to_id = int(reply_to_id)
        except (TypeError, ValueError):
            return JsonResponse({'error': 'Reply target must be a message in this chat.'}, status=400)
        reply_to = _message_queryset(conversation, request.user).filter(
            pk=reply_to_id,
        ).first()
        if reply_to is None:
            return JsonResponse({'error': 'Reply target must be a visible message in this chat.'}, status=400)

    message = Message(
        conversation=conversation,
        sender=request.user,
        text=text,
        gif_url=gif_url,
        reply_to=reply_to,
        attachment_name=attachment.name if attachment else '',
        attachment_type=(
            (mimetypes.guess_type(attachment.name)[0] or '')
            if attachment
            else ''
        ),
    )
    if attachment:
        message.attachment = attachment
    with transaction.atomic():
        message.save()
        Conversation.objects.filter(pk=conversation.pk).update(
            updated_at=message.created_at,
        )
    payload = _serialize_message(
        _message_queryset(conversation, request.user).get(pk=message.pk),
        request.user,
    )
    async_to_sync(get_channel_layer().group_send)(
        f'chat_{conversation.pk}',
        {'type': 'chat_message', 'message': payload},
    )
    return JsonResponse({'message': payload}, status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['PATCH', 'DELETE'])
def message_detail_api(request, conversation_id, message_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not _user_can_access(conversation, request.user):
        return JsonResponse({'error': 'You are not a participant in this conversation.'}, status=403)
    message = get_object_or_404(
        Message.objects.filter(conversation=conversation),
        pk=message_id,
    )
    if message.sender_id != request.user.pk:
        return JsonResponse({'error': 'Only the sender can edit or delete this message.'}, status=403)

    if request.method == 'PATCH':
        data, error = _read_json(request)
        if error:
            return error
        if set(data) != {'text'}:
            return JsonResponse({'error': 'Only the message text can be edited.'}, status=400)
        text = data['text']
        if not isinstance(text, str) or len(text) > 5000:
            return JsonResponse({'error': 'Message text must be 5000 characters or fewer.'}, status=400)
        text = text.strip()
        if not text and not message.attachment and not message.gif_url:
            return JsonResponse({'error': 'A message must contain text or media.'}, status=400)
        message.text = text
        message.edited_at = timezone.now()
        message.save(update_fields=['text', 'edited_at'])
        payload = _serialize_message(
            _message_queryset(conversation, request.user).get(pk=message.pk),
            request.user,
        )
        _broadcast_chat_event(conversation, {
            'type': 'message_updated',
            'message': payload,
        })
        return JsonResponse({'message': payload})

    attachment_name = message.attachment.name if message.attachment else ''
    attachment_storage = message.attachment.storage if message.attachment else None
    with transaction.atomic():
        message.delete()
        latest_message = conversation.messages.order_by(
            '-created_at',
            '-pk',
        ).values('created_at').first()
        Conversation.objects.filter(pk=conversation.pk).update(
            updated_at=(
                latest_message['created_at']
                if latest_message
                else conversation.created_at
            ),
        )
        if attachment_name and attachment_storage:
            transaction.on_commit(
                lambda: attachment_storage.delete(attachment_name),
            )
    _broadcast_chat_event(conversation, {
        'type': 'message_deleted',
        'message_id': message_id,
    })
    return JsonResponse({'deleted': True})


@api_view(['POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['POST'])
def message_reactions_api(request, conversation_id, message_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not _user_can_access(conversation, request.user):
        return JsonResponse({'error': 'You are not a participant in this conversation.'}, status=403)
    message = get_object_or_404(
        _message_queryset(conversation, request.user),
        pk=message_id,
    )
    data, error = _read_json(request)
    if error:
        return error
    emoji = data.get('emoji')
    if not isinstance(emoji, str) or not emoji.strip() or len(emoji) > 16:
        return JsonResponse({'error': 'Choose a valid reaction.'}, status=400)
    emoji = emoji.strip()
    reacted = data.get('reacted')
    if not isinstance(reacted, bool):
        return JsonResponse({'error': 'Reaction state must be true or false.'}, status=400)
    if reacted:
        MessageReaction.objects.get_or_create(
            message=message,
            user=request.user,
            emoji=emoji,
        )
    else:
        MessageReaction.objects.filter(
            message=message,
            user=request.user,
            emoji=emoji,
        ).delete()
    updated_message = _message_queryset(conversation, request.user).get(
        pk=message.pk,
    )
    payload = _serialize_message(updated_message, request.user)
    _broadcast_chat_event(conversation, {
        'type': 'message_updated',
        'message': payload,
    })
    return JsonResponse({'message': payload})


@api_view(['POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['POST'])
def hide_message_api(request, conversation_id, message_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not _user_can_access(conversation, request.user):
        return JsonResponse({'error': 'You are not a participant in this conversation.'}, status=403)
    message = get_object_or_404(
        Message.objects.filter(conversation=conversation),
        pk=message_id,
    )
    MessageHidden.objects.get_or_create(message=message, user=request.user)
    return JsonResponse({'hidden': True})


@api_view(['POST'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['POST'])
def forward_message_api(request, conversation_id, message_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    source_conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not _user_can_access(source_conversation, request.user):
        return JsonResponse({'error': 'You are not a participant in this conversation.'}, status=403)
    source = get_object_or_404(
        _message_queryset(source_conversation, request.user),
        pk=message_id,
    )
    data, error = _read_json(request)
    if error:
        return error
    target_id = data.get('conversation_id')
    if isinstance(target_id, bool) or not isinstance(target_id, int):
        return JsonResponse({'error': 'Choose a conversation to forward to.'}, status=400)
    target_conversation = get_object_or_404(Conversation, pk=target_id)
    if not _user_can_access(target_conversation, request.user):
        return JsonResponse({'error': 'You are not a participant in the target conversation.'}, status=403)

    forwarded = Message(
        conversation=target_conversation,
        sender=request.user,
        text=source.text,
        gif_url=source.gif_url,
        forwarded_from=source.sender.username,
    )
    if source.attachment:
        attachment_name = (
            source.attachment_name
            or source.attachment.name.rsplit('/', 1)[-1]
        )
        with source.attachment.open('rb') as source_file:
            forwarded.attachment.save(
                attachment_name,
                ContentFile(source_file.read()),
                save=False,
            )
        forwarded.attachment_name = attachment_name
        forwarded.attachment_type = source.attachment_type
    with transaction.atomic():
        forwarded.save()
        Conversation.objects.filter(pk=target_conversation.pk).update(
            updated_at=forwarded.created_at,
        )
    payload = _serialize_message(
        _message_queryset(target_conversation, request.user).get(pk=forwarded.pk),
        request.user,
    )
    async_to_sync(get_channel_layer().group_send)(
        f'chat_{target_conversation.pk}',
        {'type': 'chat_message', 'message': payload},
    )
    return JsonResponse({'message': payload}, status=201)


@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
@require_http_methods(['GET'])
def giphy_gifs_api(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    api_key = getattr(settings, 'GIPHY_API_KEY', '')
    if not api_key:
        return JsonResponse(
            {'error': 'GIF search needs GIPHY_API_KEY configured on the server.'},
            status=503,
        )
    query = request.GET.get('q', '').strip()
    if not query or len(query) > 80:
        return JsonResponse({'error': 'Enter a search term of 1 to 80 characters.'}, status=400)

    params = urlencode({
        'api_key': api_key,
        'q': query,
        'limit': 18,
        'rating': 'pg',
        'lang': 'en',
    })
    giphy_request = Request(
        f'https://api.giphy.com/v1/gifs/search?{params}',
        headers={'Accept': 'application/json'},
    )
    try:
        with urlopen(giphy_request, timeout=8) as response:
            payload = json.loads(response.read())
    except HTTPError as error:
        logger.warning('GIPHY GIF search returned HTTP %s.', error.code)
        return JsonResponse({'error': 'GIF search is temporarily unavailable.'}, status=502)
    except (URLError, TimeoutError) as error:
        logger.warning('GIPHY GIF search failed: %s', error)
        return JsonResponse({'error': 'GIF search is temporarily unavailable.'}, status=502)
    except (JSONDecodeError, UnicodeDecodeError):
        logger.warning('GIPHY GIF search returned invalid JSON.')
        return JsonResponse({'error': 'GIF search returned an invalid response.'}, status=502)

    if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
        logger.warning('GIPHY GIF search returned an unexpected response shape.')
        return JsonResponse({'error': 'GIF search returned an invalid response.'}, status=502)

    gifs = []
    for item in payload['data']:
        images = item.get('images', {}) if isinstance(item, dict) else {}
        if not isinstance(images, dict):
            continue
        gif = images.get('fixed_height') or images.get('original')
        preview = images.get('fixed_height_small') or gif
        if not isinstance(gif, dict) or not isinstance(preview, dict):
            continue
        gif_url = gif.get('url')
        preview_url = preview.get('url')
        if (
            not _valid_giphy_gif_url(gif_url)
            or not _valid_giphy_gif_url(preview_url)
        ):
            continue
        title = item.get('title', 'GIF') if isinstance(item, dict) else 'GIF'
        gifs.append({
            'id': str(item.get('id', '')),
            'title': title[:120] if isinstance(title, str) else 'GIF',
            'url': gif_url,
            'preview_url': preview_url,
        })
    return JsonResponse({'gifs': gifs})
