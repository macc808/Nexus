from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.groups.models import Group
from apps.posts.models import Post, PostComment
from apps.reviews.models import Review

User = get_user_model()


class AdminUserSerializer(serializers.ModelSerializer):
    posts_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'is_active',
            'is_staff',
            'date_joined',
            'posts_count',
        )
        read_only_fields = fields


class UserStatusSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()


class AdminUsersApi(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        users = User.objects.annotate(posts_count=Count('posts')).order_by('username')
        search = request.query_params.get('search', '').strip()
        if search:
            users = users.filter(
                Q(username__icontains=search) | Q(email__icontains=search),
            )
        active = request.query_params.get('active')
        if active in {'true', 'false'}:
            users = users.filter(is_active=(active == 'true'))
        users = users[:100]
        return Response({'users': AdminUserSerializer(users, many=True).data})


class AdminUserStatusApi(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, user_id):
        user = get_object_or_404(User, pk=user_id)
        if user.pk == request.user.pk or user.is_staff or user.is_superuser:
            return Response(
                {'error': 'This administrator account cannot be changed here.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = UserStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.is_active = serializer.validated_data['is_active']
        user.save(update_fields=['is_active'])
        return Response(AdminUserSerializer(
            User.objects.annotate(posts_count=Count('posts')).get(pk=user.pk),
        ).data)


class AdminContentApi(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        posts = Post.objects.select_related('author', 'group').order_by('-created_at')[:100]
        groups = Group.objects.select_related('owner').annotate(
            member_count=Count('memberships'),
        ).order_by('-created_at')[:100]
        reviews = Review.objects.select_related(
            'user',
            'post',
            'group',
        ).order_by('-created_at')[:100]
        comments = PostComment.objects.select_related(
            'author',
            'post',
        ).order_by('-created_at')[:100]
        return Response({
            'posts': [
                {
                    'id': post.pk,
                    'title': post.title,
                    'author': post.author.username,
                    'group': post.group.name if post.group_id else '',
                    'created_at': post.created_at,
                }
                for post in posts
            ],
            'groups': [
                {
                    'id': group.pk,
                    'name': group.name,
                    'owner': group.owner.username,
                    'member_count': group.member_count,
                }
                for group in groups
            ],
            'reviews': [
                {
                    'id': review.pk,
                    'username': review.user.username,
                    'rating': review.rating,
                    'text': review.text,
                    'target': (
                        review.post.title
                        if review.post_id
                        else review.group.name
                    ),
                    'created_at': review.created_at,
                }
                for review in reviews
            ],
            'comments': [
                {
                    'id': comment.pk,
                    'author': comment.author.username,
                    'post': comment.post.title,
                    'text': comment.text,
                    'created_at': comment.created_at,
                }
                for comment in comments
            ],
        })


class AdminPostModerationApi(APIView):
    permission_classes = [IsAdminUser]

    def delete(self, request, post_id):
        post = get_object_or_404(Post, pk=post_id)
        post.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminReviewModerationApi(APIView):
    permission_classes = [IsAdminUser]

    def delete(self, request, review_id):
        review = get_object_or_404(Review, pk=review_id)
        review.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminGroupModerationApi(APIView):
    permission_classes = [IsAdminUser]

    def delete(self, request, group_id):
        group = get_object_or_404(Group, pk=group_id)
        group.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminCommentModerationApi(APIView):
    permission_classes = [IsAdminUser]

    def delete(self, request, comment_id):
        comment = get_object_or_404(PostComment, pk=comment_id)
        comment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
