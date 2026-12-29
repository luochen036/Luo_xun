from django.db import models


class Login(models.Model):
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    expires = models.DateTimeField()


class UserPresence(models.Model):
    user = models.OneToOneField('auth.User', on_delete=models.CASCADE, related_name='presence_setting')
    mode = models.CharField(max_length=12, default='online')
    text = models.CharField(max_length=30, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
