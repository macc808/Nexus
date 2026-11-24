from django.urls import path

from .api import ReviewDetailApi, ReviewsApi

urlpatterns = [
    path('', ReviewsApi.as_view(), name='reviews_api'),
    path('<int:review_id>/', ReviewDetailApi.as_view(), name='review_detail_api'),
]
