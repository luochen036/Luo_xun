from secrets import token_urlsafe

from django.core.cache import cache
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response

from . import monitoring, settings_store
from .models import OpsAudit


def _audit_rows(limit=30):
    return [{'id': row.pk, 'actor': row.actor_name, 'action': row.action, 'detail': row.detail,
             'created_at': row.created_at.isoformat()}
            for row in OpsAudit.objects.order_by('-pk')[:limit]]


@api_view(['GET'])
@permission_classes([AllowAny])
def public_config(request):
    return Response(settings_store.public_config())


@api_view(['GET'])
@permission_classes([IsAdminUser])
def overview(request):
    return Response(monitoring.collect(record=True, include_history=True))


@api_view(['GET', 'PUT'])
@permission_classes([IsAdminUser])
def settings_view(request):
    if request.method == 'GET':
        return Response({'settings': settings_store.get_settings(), 'defaults': settings_store.DEFAULTS,
                         'audit': _audit_rows()})
    try:
        config, changed = settings_store.update_settings(request.user, request.data)
    except ValueError as exc:
        raise ValidationError({'detail': str(exc)})
    if changed:
        from config.events import notify_all
        notify_all('config.changed', config)
    return Response({'settings': config, 'changed': changed, 'audit': _audit_rows()})


@api_view(['GET'])
@permission_classes([IsAdminUser])
def audit(request):
    return Response({'items': _audit_rows(60)})


@api_view(['POST'])
@permission_classes([IsAdminUser])
def admin_ticket(request):
    value = token_urlsafe(32)
    cache.set('ops-ticket:' + value, (request.user.pk, request.auth['sid']), 30)
    return Response({'ticket': value})
