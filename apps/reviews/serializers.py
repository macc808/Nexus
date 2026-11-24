from rest_framework import serializers

from apps.groups.models import Group
from apps.posts.models import Post

from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    post_id = serializers.PrimaryKeyRelatedField(
        source='post',
        queryset=Post.objects.all(),
        required=False,
        write_only=False,
        allow_null=True,
    )
    group_id = serializers.PrimaryKeyRelatedField(
        source='group',
        queryset=Group.objects.all(),
        required=False,
        write_only=False,
        allow_null=True,
    )

    class Meta:
        model = Review
        fields = (
            'id',
            'username',
            'post_id',
            'group_id',
            'rating',
            'text',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'username', 'created_at', 'updated_at')

    def validate_rating(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError('Rating must be between 1 and 5.')
        return value

    def validate(self, attrs):
        post = attrs.get('post')
        group = attrs.get('group')
        if (post is None) == (group is None):
            raise serializers.ValidationError(
                'A review must target exactly one post or community.',
            )
        return attrs
