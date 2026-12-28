from django.urls import path

from . import views

urlpatterns = [
    path('spaces', views.spaces),
    path('spaces/<uuid:space_id>/members', views.invite),
    path('spaces/<uuid:space_id>/members/<int:user_id>', views.remove),
    path('spaces/<uuid:space_id>/accept', views.accept),
    path('spaces/<uuid:space_id>/sheets', views.create_sheet),
    path('sheets/<uuid:sheet_id>', views.snapshot),
    path('sheets/<uuid:sheet_id>/presence', views.presence),
    path('sheets/<uuid:sheet_id>/operations', views.operations),
    path('sheets/<uuid:sheet_id>/revisions', views.revisions),
]
