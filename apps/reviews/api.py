from django.shortcuts import get_object_or_404
from django.db.models import Avg, Count
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.groups.models import Group, GroupMember
from apps.posts.api import _post_queryset

from .models import Review
from .serializers import ReviewSerializer


def _review_target(request, post_id=None, group_id=None):
    if (post_id is None) == (group_id is None):
        return None, Response(
            {'error': 'Provide exactly one post_id or group_id.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if post_id is not None:
        post = _post_queryset(request.user).filter(pk=post_id).first()
        if post is None:
            return None, Response({'error': 'Post not found.'}, status=404)
        return {'post': post}, None
    group = get_object_or_404(Group, pk=group_id)
    if (
        not request.user.is_authenticated
        or not GroupMember.objects.filter(group=group, user=request.user).exists()
    ):
        return None, Response({'error': 'Join the community to view reviews.'}, status=403)
    return {'group': group}, None


class ReviewsApi(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        post_id = request.query_params.get('post_id')
        group_id = request.query_params.get('group_id')
        try:
            post_id = int(post_id) if post_id else None
            group_id = int(group_id) if group_id else None
        except ValueError:
            return Response({'error': 'Target IDs must be integers.'}, status=400)
        target, error = _review_target(request, post_id, group_id)
        if error:
            return error
        reviews = Review.objects.filter(**target).select_related('user')
        aggregate = reviews.aggregate(
            average_rating=Avg('rating'),
            count=Count('pk'),
        )
        viewer_review = (
            reviews.filter(user=request.user).first()
            if request.user.is_authenticated
            else None
        )
        data = ReviewSerializer(reviews[:100], many=True).data
        return Response({
            'reviews': data,
            'average_rating': aggregate['average_rating'],
            'count': aggregate['count'],
            'viewer_review': (
                ReviewSerializer(viewer_review).data if viewer_review else None
            ),
            'viewer_review_id': viewer_review.pk if viewer_review else None,
        })

    def post(self, request):
        if not request.user.is_authenticated:
            return Response(
                {'error': 'Authentication required.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = {
            key: serializer.validated_data[key]
            for key in ('post', 'group')
            if key in serializer.validated_data
        }
        resolved_target, error = _review_target(
            request,
            post_id=target.get('post').pk if target.get('post') else None,
            group_id=target.get('group').pk if target.get('group') else None,
        )
        if error:
            return error
        if 'post' in resolved_target and resolved_target['post'].author_id == request.user.pk:
            return Response(
                {'error': 'You cannot review your own post.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        review, created = Review.objects.update_or_create(
            user=request.user,
            defaults={
                **resolved_target,
                'rating': serializer.validated_data['rating'],
                'text': serializer.validated_data.get('text', ''),
            },
            **resolved_target,
        )
        return Response(
            ReviewSerializer(review).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ReviewDetailApi(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, review_id):
        review = get_object_or_404(Review, pk=review_id)
        if review.user_id != request.user.pk and not request.user.is_staff:
            return Response({'error': 'You cannot remove this review.'}, status=403)
        review.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
