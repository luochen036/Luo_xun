import getpass
import os
import sys

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = '创建、提升、撤销管理员账号，或重置管理员密码'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--create', action='store_true', help='账号不存在时创建（需 LX_ADMIN_PASSWORD 或终端输入密码）')
        parser.add_argument('--revoke', action='store_true', help='撤销管理员身份')
        parser.add_argument('--reset-password', action='store_true', help='用 LX_ADMIN_PASSWORD 重置密码')

    def _password(self):
        value = os.environ.get('LX_ADMIN_PASSWORD')
        if not value:
            if not sys.stdin.isatty():
                raise CommandError('请通过环境变量 LX_ADMIN_PASSWORD 提供密码，或在交互终端中运行')
            value = getpass.getpass('设置管理员密码（至少 8 位）：')
            if getpass.getpass('再次输入：') != value:
                raise CommandError('两次输入的密码不一致')
        if not 8 <= len(value) <= 128:
            raise CommandError('密码长度需为 8–128 个字符')
        return value

    def handle(self, *args, **options):
        User = get_user_model()
        username = options['username'].strip()
        user = User.objects.filter(username=username).first()
        if options['revoke']:
            if not user:
                raise CommandError('用户不存在')
            user.is_staff = False
            user.is_superuser = False
            user.save(update_fields=['is_staff', 'is_superuser'])
            self.stdout.write(self.style.SUCCESS(f'已撤销 {username} 的管理员身份（普通账号保留）'))
            return
        if not user:
            if not options['create']:
                raise CommandError('用户不存在；添加 --create 可创建新的管理员账号')
            if not all(c.isalnum() or c in '_@.+-' for c in username) or not 1 <= len(username) <= 32:
                raise CommandError('用户名仅支持 1–32 个文字、数字及 _@.+-')
            password = self._password()
            user = User.objects.create_user(username=username, password=password)
        elif options['reset_password']:
            user.set_password(self._password())
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.save()
        self.stdout.write(self.style.SUCCESS(f'{username} 已是管理员，可访问 /#/admin 登录控制台'))
