from django.urls import path

from apps.posts.api import (
    post_comments_api,
    post_image_api,
    post_like_api,
    post_repost_api,
    posts_api,
)
from apps.posts.views import create_post
from apps.profiles.views import connections_api, profile_api, profile_view
from apps.chat.api import (
    chat_attachment_api,
    conversation_messages_api,
    conversations_api,
)
from apps.groups.api import (
    group_detail_api,
    group_membership_api,
    group_post_detail_api,
    group_posts_api,
    groups_api,
)

from .views import home, login_view, logout_view, register_view

urlpatterns = [
    path('', home, name='home'),
    path('login/', login_view, name='login'),
    path('register/', register_view, name='register'),
    path('logout/', logout_view, name='logout'),
    path('post/create/', create_post, name='create_post'),
    path('profile/<str:username>/', profile_view, name='profile'),
    path('api/profiles/<str:username>/', profile_api, name='profile_api'),
    path(
        'api/profiles/<str:username>/connections/',
        connections_api,
        name='connections_api',
    ),
    path('api/posts/', posts_api, name='posts_api'),
    path('api/posts/<int:post_id>/image/', post_image_api, name='post_image_api'),
    path('api/posts/<int:post_id>/like/', post_like_api, name='post_like_api'),
    path(
        'api/posts/<int:post_id>/comments/',
        post_comments_api,
        name='post_comments_api',
    ),
    path(
        'api/posts/<int:post_id>/repost/',
        post_repost_api,
        name='post_repost_api',
    ),
    path('api/groups/', groups_api, name='groups_api'),
    path('api/groups/<slug:slug>/', group_detail_api, name='group_detail_api'),
    path(
        'api/groups/<slug:slug>/membership/',
        group_membership_api,
        name='group_membership_api',
    ),
    path(
        'api/groups/<slug:slug>/posts/',
        group_posts_api,
        name='group_posts_api',
    ),
    path(
        'api/groups/<slug:slug>/posts/<int:post_id>/',
        group_post_detail_api,
        name='group_post_detail_api',
    ),
    path('api/chats/', conversations_api, name='conversations_api'),
    path(
        'api/chats/<int:conversation_id>/messages/',
        conversation_messages_api,
        name='conversation_messages_api',
    ),
    path(
        'api/chats/<int:conversation_id>/messages/<int:message_id>/attachment/',
        chat_attachment_api,
        name='chat_attachment_api',
    ),
]
