import uuid

from django.conf import settings
from django.db import models


class Space(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=80)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class SpaceMember(models.Model):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='members')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    joined_at = models.DateTimeField(null=True)  # NULL: invitation, no access

    class Meta:
        unique_together = ('space', 'user')


class Resource(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='resources')
    parent = models.ForeignKey('self', null=True, on_delete=models.PROTECT, related_name='children')
    name = models.CharField(max_length=255)
    file = models.OneToOneField('files.FileObject', null=True, on_delete=models.PROTECT)
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now=True)


def blank_sheet():
    return {'rows': list(range(1, 17)), 'columns': list(range(1, 9)), 'cells': {}}


class Sheet(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='sheets')
    title = models.CharField(max_length=80)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    revision = models.PositiveBigIntegerField(default=0)
    # ponytail: small lab sheets only. Normalize sparse cells if snapshots exceed 512 KiB.
    state = models.JSONField(default=blank_sheet)
    next_axis_id = models.PositiveBigIntegerField(default=17)
    presence_version = models.PositiveBigIntegerField(default=0)


class SheetRevision(models.Model):
    sheet = models.ForeignKey(Sheet, on_delete=models.CASCADE, related_name='revisions')
    revision = models.PositiveBigIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    op_id = models.UUIDField()
    operations = models.JSONField()
    committed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('sheet', 'revision'), ('sheet', 'op_id')]


class Presence(models.Model):
    sheet = models.ForeignKey(Sheet, on_delete=models.CASCADE, related_name='connections')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    connection_id = models.UUIDField()
    seen = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('sheet', 'user', 'connection_id')


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='documents')
    title = models.CharField(max_length=80)
    kind = models.CharField(max_length=12)
    # NULL only for documents created before 0004; the space owner acts as creator for those.
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    revision = models.PositiveBigIntegerField(default=0)
    byte_count = models.PositiveIntegerField(default=0)
    # A restore starts a new epoch whose first update is a full-state snapshot.
    epoch = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)


class DocumentUpdate(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='updates')
    revision = models.PositiveBigIntegerField()
    epoch = models.PositiveIntegerField(default=1)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    op_id = models.UUIDField()
    payload = models.BinaryField()
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('document', 'revision'), ('document', 'op_id')]


class DocumentReader(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='readers')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    connection_id = models.UUIDField()
    seen = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('document', 'user', 'connection_id')
