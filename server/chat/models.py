from django.contrib.auth.models import User
from django.db import models
from django.db.models import F, Q


class FriendRequest(models.Model):
    from_user = models.ForeignKey(User, models.CASCADE, related_name='sent_requests')
    to_user = models.ForeignKey(User, models.CASCADE, related_name='received_requests')
    status = models.CharField(max_length=12, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=~Q(from_user=F('to_user')), name='request_not_self')]


class Friendship(models.Model):
    user_low = models.ForeignKey(User, models.CASCADE, related_name='higher_friends')
    user_high = models.ForeignKey(User, models.CASCADE, related_name='lower_friends')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(user_low__lt=F('user_high')), name='friend_order'),
            models.UniqueConstraint(fields=['user_low', 'user_high'], name='unique_friend_pair'),
        ]


class Conversation(models.Model):
    type = models.CharField(max_length=6)
    name = models.CharField(max_length=64, blank=True)
    owner = models.ForeignKey(User, models.PROTECT, null=True)
    direct_key = models.CharField(max_length=45, unique=True, null=True)
    next_seq = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    members = models.ManyToManyField(User, through='ConversationMember', related_name='chats')


class ConversationMember(models.Model):
    conversation = models.ForeignKey(Conversation, models.CASCADE)
    user = models.ForeignKey(User, models.CASCADE)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['conversation', 'user'], name='unique_chat_member')]


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, models.CASCADE)
    seq = models.PositiveBigIntegerField()
    sender = models.ForeignKey(User, models.PROTECT)
    client_msg_id = models.UUIDField()
    content = models.TextField()
    file = models.ForeignKey('files.FileObject', null=True, blank=True, on_delete=models.PROTECT, related_name='chat_messages')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['conversation', 'seq'], name='unique_chat_seq'),
            models.UniqueConstraint(fields=['sender', 'client_msg_id'], name='unique_sender_msg'),
        ]
