from django.urls import include, path
from accounts import views
from .events import ticket

urlpatterns = [path('api/v1/', include([
    path('auth/register', views.login, {'register': True}),
    path('auth/login', views.login),
    path('auth/token/refresh', views.refresh),
    path('auth/logout', views.logout),
    path('users/me', views.me),
    path('presence/status', views.set_presence),
    path('realtime/ticket', ticket),
    path('', include('chat.urls')),
    path('', include('files.urls')),
    path('', include('collab.urls')),
    path('', include('ops.urls')),
]))]
