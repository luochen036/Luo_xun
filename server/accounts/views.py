from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import AccessToken

from .models import Login
from .presence import effective, preference, set_status


def web(request):
    # Non-simple request header plus same-origin policy; never accept a cookie from desktop mode.
    kind = request.headers.get('X-LX-Client')
    if kind == 'desktop':
        return False
    if kind != 'web' or request.headers.get('Origin') != request.build_absolute_uri('/').rstrip('/'):
        raise PermissionDenied('请使用同源页面登录')
    return True


def profile(user):
    mode, text = preference(user.pk)
    return {'id': user.pk, 'username': user.username, 'status': mode, 'text': text,
            'role': 'admin' if user.is_staff and user.is_active else 'user'}


def issue(session):
    token = AccessToken.for_user(session.user)
    token['sid'] = session.pk
    return {'access': str(token), 'user': profile(session.user)}


@api_view(['POST'])
@permission_classes([])
@authentication_classes([])
def login(request, register=False):
    browser = web(request)
    name, password = request.data.get('username'), request.data.get('password')
    if not isinstance(name, str) or not isinstance(password, str) or not 1 <= len(name.strip()) <= 32 or not 8 <= len(password) <= 128:
        raise ValidationError({'detail': '用户名 1–32 字，密码 8–128 字'})
    name = name.strip()
    if register:
        from ops.settings_store import get_setting
        if not get_setting('registration_enabled'):
            raise PermissionDenied('管理员暂未开放新用户注册')
        if not all(c.isalnum() or c in '_@.+-' for c in name):
            raise ValidationError({'detail': '用户名仅支持文字、数字及 _@.+-'})
        try:
            with transaction.atomic():
                user = User.objects.create_user(username=name, password=password)
        except IntegrityError:
            return Response({'detail': '该用户名已被使用'}, status=409)
    else:
        user = authenticate(username=name, password=password)
        if not user:
            return Response({'detail': '用户名或密码不正确'}, status=401)
    secret = token_urlsafe(48)
    session = Login.objects.create(user=user, digest=sha256(secret.encode()).hexdigest(),
                                   expires=timezone.now()+timedelta(days=7))
    response = Response(issue(session))
    if browser:
        response.set_cookie('lx_refresh', secret, max_age=604800, secure=request.is_secure(),
                            httponly=True, samesite='Strict', path='/api/v1/auth/')
    else:
        response.data['refresh'] = secret
    return response


@api_view(['POST'])
@permission_classes([])
@authentication_classes([])
def refresh(request):
    secret = request.COOKIES.get('lx_refresh') if web(request) else request.data.get('refresh')
    if isinstance(secret, str):
        session = Login.objects.select_related('user').filter(digest=sha256(secret.encode()).hexdigest(),
            expires__gt=timezone.now(), user__is_active=True).first()
        if session:
            return Response(issue(session))
    return Response({'detail': '请重新登录'}, status=401)


@api_view(['POST'])
def logout(request):
    from config.events import revoke
    sid = request.auth['sid']
    Login.objects.filter(pk=sid, user=request.user).delete()
    revoke(sid)
    response = Response(status=204)
    response.delete_cookie('lx_refresh', path='/api/v1/auth/')
    return response


@api_view(['GET'])
def me(request):
    return Response(profile(request.user))


@api_view(['POST'])
def set_presence(request):
    mode = request.data.get('status')
    if mode not in ('online', 'offline', 'custom'):
        raise ValidationError('状态只能是在线、离线或自定义')
    text = request.data.get('text', '')
    if not isinstance(text, str):
        raise ValidationError('自定义状态必须是文本')
    text = text.strip()
    if mode == 'custom' and (not 1 <= len(text) <= 30 or any(ord(c) < 32 or ord(c) == 127 for c in text)):
        raise ValidationError('自定义状态为 1–30 个字符，不能包含控制字符')
    mode, text = set_status(request.user.pk, mode, text if mode == 'custom' else '')
    return Response({'status': mode, 'text': text, 'effective': effective(request.user.pk)})
