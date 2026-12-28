from django.utils import timezone
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.exceptions import AuthenticationFailed
from .models import Login


class Authentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if not Login.objects.filter(pk=validated_token.get('sid'), user=user, expires__gt=timezone.now()).exists():
            raise AuthenticationFailed('登录已失效')
        return user
