from django.conf import settings
from django.db import models


class SystemSetting(models.Model):
    key = models.CharField(max_length=48, primary_key=True)
    value = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name='+')


class OpsAudit(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                              on_delete=models.SET_NULL, related_name='+')
    actor_name = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=48)
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
