from django.urls import path

from . import views

urlpatterns = [
    path('config', views.public_config),
    path('admin/overview', views.overview),
    path('admin/settings', views.settings_view),
    path('admin/audit', views.audit),
    path('admin/ticket', views.admin_ticket),
]
