from django.urls import path

from apps.posts.views import create_post
from apps.profiles.views import profile_view

from .views import home, login_view, logout_view, register_view

urlpatterns = [
    path('', home, name='home'),
    path('login/', login_view, name='login'),
    path('register/', register_view, name='register'),
    path('logout/', logout_view, name='logout'),
    path('post/create/', create_post, name='create_post'),
    path('profile/<str:username>/', profile_view, name='profile'),
]
