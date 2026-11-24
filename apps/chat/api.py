import json
import mimetypes
from json import JSONDecodeError

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from .models import ChatParticipant, Conversation, Message

User = get_user_model()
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


def _serialize_message(message):
    return {
        'id': message.pk,
        'sender': message.sender.username,
        'text': message.text,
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
        'created_at': message.created_at.isoformat(),
    }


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


def _serialize_conversation(conversation, viewer):
    participants = list(
        conversation.participants.exclude(pk=viewer.pk).values_list('username', flat=True)
    )
    last_message = conversation.messages.select_related('sender').order_by(
        '-created_at',
        '-pk',
    ).first()
    return {
        'id': conversation.pk,
        'kind': conversation.kind,
        'name': conversation.name or ', '.join(participants),
        'participants': participants,
        'last_message': _serialize_message(last_message) if last_message else None,
        'updated_at': conversation.updated_at.isoformat(),
    }


def _user_can_access(conversation, user):
    return ChatParticipant.objects.filter(conversation=conversation, user=user).exists()


@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def conversations_api(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)

    if request.method == 'GET':
        conversations = (
            Conversation.objects.filter(memberships__user=request.user)
            .distinct()
            .prefetch_related('participants')
            .order_by('-updated_at', '-pk')[:100]
        )
        return JsonResponse({
            'conversations': [
                _serialize_conversation(conversation, request.user)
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
        name = data.get('name')
        usernames = data.get('participants')
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            return JsonResponse({'error': 'Group chat name must be between 1 and 100 characters.'}, status=400)
        if (
            not isinstance(usernames, list)
            or not all(isinstance(username, str) for username in usernames)
        ):
            return JsonResponse({'error': 'Participants must be a list of usernames.'}, status=400)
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
        if len(participant_ids) < 3:
            return JsonResponse({'error': 'A group chat needs at least two other participants.'}, status=400)
        if len(participant_ids) > 20:
            return JsonResponse({'error': 'A group chat can have at most 20 participants.'}, status=400)
        with transaction.atomic():
            conversation = Conversation.objects.create(
                kind=Conversation.Kind.GROUP,
                name=name.strip(),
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


@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def conversation_messages_api(request, conversation_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    conversation = get_object_or_404(Conversation, pk=conversation_id)
    if not _user_can_access(conversation, request.user):
        return JsonResponse({'error': 'You are not a participant in this conversation.'}, status=403)

    if request.method == 'GET':
        messages = list(
            conversation.messages.select_related('sender')
            .order_by('-created_at', '-pk')[:100]
        )
        messages.reverse()
        return JsonResponse({'messages': [_serialize_message(message) for message in messages]})

    if request.content_type.startswith('multipart/form-data'):
        text = request.POST.get('text', '')
        attachment = request.FILES.get('attachment')
        if set(request.FILES) - {'attachment'}:
            return JsonResponse({'error': 'Only one attachment is allowed.'}, status=400)
    elif request.content_type == 'application/json':
        data, error = _read_json(request)
        if error:
            return error
        text = data.get('text', '')
        attachment = None
    else:
        return JsonResponse({'error': 'Send a message as JSON or multipart form data.'}, status=415)

    if not isinstance(text, str) or len(text) > 5000:
        return JsonResponse({'error': 'Message text must be 5000 characters or fewer.'}, status=400)
    text = text.strip()
    if attachment:
        extension = '.' + attachment.name.rsplit('.', 1)[-1].lower() if '.' in attachment.name else ''
        if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
            return JsonResponse({'error': 'This file type is not supported.'}, status=400)
        if attachment.size > MAX_ATTACHMENT_SIZE:
            return JsonResponse({'error': 'Attachments must be 25 MB or smaller.'}, status=400)
    if not text and not attachment:
        return JsonResponse({'error': 'Write a message or attach a file.'}, status=400)

    message = Message(
        conversation=conversation,
        sender=request.user,
        text=text,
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
    payload = _serialize_message(message)
    async_to_sync(get_channel_layer().group_send)(
        f'chat_{conversation.pk}',
        {'type': 'chat_message', 'message': payload},
    )
    return JsonResponse({'message': payload}, status=201)
