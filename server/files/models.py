from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone


def expires_at():
    return timezone.now() + timedelta(days=7)


class FileObject(models.Model):
    # UUID is also the private storage key. Never use the display name for I/O.
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    mime = models.CharField(max_length=255, blank=True)
    state = models.CharField(max_length=16, default='uploading')
    sender_sha256 = models.CharField(max_length=64, blank=True)
    server_sha256 = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True)

    @property
    def directory(self):
        return settings.MEDIA_ROOT / self.id.hex


class UploadSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    file = models.OneToOneField(FileObject, on_delete=models.CASCADE)
    chunk_size = models.PositiveIntegerField()
    total_chunks = models.PositiveIntegerField()
    received_bytes = models.PositiveBigIntegerField(default=0)
    status = models.CharField(max_length=16, default='uploading')
    expires_at = models.DateTimeField(default=expires_at, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def expire_if_due(self):
        # Called with session and file locked. Retain chunk rows as evidence.
        if self.status == 'uploading' and self.expires_at <= timezone.now():
            self.status = 'expired'
            self.save()
            self.file.state = 'failed'
            self.file.save()
            TransferEvent.objects.create(upload=self, actor_id=self.file.owner_id, event_type='expired')


class UploadChunk(models.Model):
    upload = models.ForeignKey(UploadSession, on_delete=models.CASCADE, related_name='chunks')
    chunk_index = models.PositiveIntegerField()
    offset_start = models.PositiveBigIntegerField()
    size_bytes = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['upload', 'chunk_index'], name='unique_upload_chunk')]


class Transfer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    file = models.ForeignKey(FileObject, on_delete=models.PROTECT)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=16, default='created')
    recipient_sha256 = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['file', 'recipient'], name='unique_file_recipient')]


class TransferEvent(models.Model):
    upload = models.ForeignKey(UploadSession, null=True, on_delete=models.CASCADE)
    transfer = models.ForeignKey(Transfer, null=True, on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    event_type = models.CharField(max_length=32)
    chunk_index = models.PositiveIntegerField(null=True)
    offset_start = models.PositiveBigIntegerField(null=True)
    offset_end = models.PositiveBigIntegerField(null=True)
    bytes = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    detail = models.JSONField(default=dict)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=models.Q(upload__isnull=False) | models.Q(transfer__isnull=False),
            name='event_has_source',
        )]
