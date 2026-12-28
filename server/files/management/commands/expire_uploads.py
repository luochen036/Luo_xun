from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from files.models import UploadSession


class Command(BaseCommand):
    help = '关闭过期上传，清理未完成对象，保留偏移记录和已完成文件。可每日执行。'

    def handle(self, **options):
        due = UploadSession.objects.filter(expires_at__lte=timezone.now()).exclude(status='completed')
        removed = 0
        for pk in due.values_list('pk', flat=True).iterator():
            with transaction.atomic():
                upload = UploadSession.objects.select_related('file').select_for_update().get(pk=pk)
                upload.expire_if_due()
            if upload.status not in ('expired', 'failed') or upload.file.state != 'failed':
                continue
            directory = upload.file.directory
            if not directory.is_dir() or directory.is_symlink():
                continue
            for path in directory.iterdir():
                if path.name in ('merging', 'content') or path.name.removesuffix('.tmp').isdigit():
                    path.unlink(missing_ok=True)
            directory.rmdir()
            removed += 1
        self.stdout.write(f'已清理 {removed} 个过期或失败的对象')
