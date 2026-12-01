from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Appointment, Assessment, Message, Announcement, DashboardContent

User = get_user_model()


class ConversationUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name']


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'is_staff', 'is_superuser']
        read_only_fields = ['id', 'is_staff', 'is_superuser']


class AppointmentSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = Appointment
        fields = ['id', 'user', 'title', 'date', 'time', 'clinician', 'notes', 'created_at']
        read_only_fields = ['id', 'created_at']


class AssessmentSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = Assessment
        fields = ['id', 'user', 'assessment_type', 'score', 'max_score', 'result', 'created_at']
        read_only_fields = ['id', 'created_at']


class MessageSerializer(serializers.ModelSerializer):
    sender = ConversationUserSerializer(read_only=True)
    recipient = ConversationUserSerializer(read_only=True)
    recipient_id = serializers.PrimaryKeyRelatedField(
        source='recipient', queryset=User.objects.none(), write_only=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            if request.user.is_staff:
                recipients = User.objects.filter(is_staff=False, is_superuser=False, is_active=True)
            else:
                recipients = User.objects.filter(is_staff=True, is_active=True)
            self.fields['recipient_id'].queryset = recipients

    class Meta:
        model = Message
        fields = ['id', 'sender', 'recipient', 'recipient_id', 'content', 'is_read', 'created_at']
        read_only_fields = ['id', 'sender', 'recipient', 'is_read', 'created_at']


class AnnouncementSerializer(serializers.ModelSerializer):
    created_by = ConversationUserSerializer(read_only=True)
    target_users = ConversationUserSerializer(many=True, read_only=True)

    class Meta:
        model = Announcement
        fields = ['id', 'title', 'content', 'is_active', 'published_at', 'created_at', 'created_by', 'target_users']
        read_only_fields = fields


class DashboardContentSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    target_users = UserSerializer(many=True, read_only=True)

    class Meta:
        model = DashboardContent
        fields = [
            'id', 'user', 'target_users', 'title', 'body', 'category', 'url', 'shared',
            'active', 'image', 'created_at',
        ]
        read_only_fields = ['id', 'created_at']
