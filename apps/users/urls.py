from django.urls import path, re_path

from apps.posts.api import (
    post_comments_api,
    post_detail_api,
    post_image_api,
    post_like_api,
    post_repost_api,
    posts_api,
)
from apps.posts.views import create_post
from apps.profiles.views import connections_api, profile_api, profile_view
from apps.chat.api import (
    chat_attachment_api,
    chat_user_search_api,
    conversation_settings_api,
    conversation_messages_api,
    conversations_api,
    forward_message_api,
    hide_message_api,
    message_detail_api,
    message_reactions_api,
    giphy_gifs_api,
)
from apps.groups.api import (
    group_detail_api,
    group_membership_api,
    group_post_detail_api,
    group_posts_api,
    groups_api,
)
from apps.users.admin_api import (
    AdminCommentModerationApi,
    AdminContentApi,
    AdminGroupModerationApi,
    AdminPostModerationApi,
    AdminReviewModerationApi,
    AdminUserStatusApi,
    AdminUsersApi,
)

from .views import frontend_app, home, login_view, logout_view, register_view

urlpatterns = [
    path('', frontend_app, name='home'),
    path('login/', login_view, name='login'),
    path('register/', register_view, name='register'),
    path('logout/', logout_view, name='logout'),
    path('legacy/', home, name='legacy_home'),
    path('post/create/', create_post, name='create_post'),
    path('profile/<str:username>/', profile_view, name='profile'),
    path('api/profiles/<str:username>/', profile_api, name='profile_api'),
    path(
        'api/profiles/<str:username>/connections/',
        connections_api,
        name='connections_api',
    ),
    path('api/posts/', posts_api, name='posts_api'),
    path('api/posts/<int:post_id>/', post_detail_api, name='post_detail_api'),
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
    path('api/chats/users/', chat_user_search_api, name='chat_user_search_api'),
    path(
        'api/chats/<int:conversation_id>/settings/',
        conversation_settings_api,
        name='conversation_settings_api',
    ),
    path(
        'api/chats/<int:conversation_id>/messages/',
        conversation_messages_api,
        name='conversation_messages_api',
    ),
    path(
        'api/chats/<int:conversation_id>/messages/<int:message_id>/',
        message_detail_api,
        name='message_detail_api',
    ),
    path(
        'api/chats/<int:conversation_id>/messages/<int:message_id>/reactions/',
        message_reactions_api,
        name='message_reactions_api',
    ),
    path(
        'api/chats/<int:conversation_id>/messages/<int:message_id>/hide/',
        hide_message_api,
        name='hide_message_api',
    ),
    path(
        'api/chats/<int:conversation_id>/messages/<int:message_id>/forward/',
        forward_message_api,
        name='forward_message_api',
    ),
    path('api/chats/gifs/', giphy_gifs_api, name='giphy_gifs_api'),
    path(
        'api/chats/<int:conversation_id>/messages/<int:message_id>/attachment/',
        chat_attachment_api,
        name='chat_attachment_api',
    ),
    path('api/admin/users/', AdminUsersApi.as_view(), name='admin_users_api'),
    path(
        'api/admin/users/<int:user_id>/',
        AdminUserStatusApi.as_view(),
        name='admin_user_status_api',
    ),
    path(
        'api/admin/content/',
        AdminContentApi.as_view(),
        name='admin_content_api',
    ),
    path(
        'api/admin/comments/<int:comment_id>/',
        AdminCommentModerationApi.as_view(),
        name='admin_comment_moderation_api',
    ),
    path(
        'api/admin/groups/<int:group_id>/',
        AdminGroupModerationApi.as_view(),
        name='admin_group_moderation_api',
    ),
    path(
        'api/admin/posts/<int:post_id>/',
        AdminPostModerationApi.as_view(),
        name='admin_post_moderation_api',
    ),
    path(
        'api/admin/reviews/<int:review_id>/',
        AdminReviewModerationApi.as_view(),
        name='admin_review_moderation_api',
    ),
    re_path(
        r'^(?:profiles/[^/]+|communities(?:/[^/]+)?|chats|notifications|admin-tools)/?$',
        frontend_app,
        name='react_app',
    ),
]
