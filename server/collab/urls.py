from django.urls import path

from . import documents, resources, views

urlpatterns = [
    path('spaces', views.spaces),
    path('spaces/<uuid:space_id>/documents', documents.create),
    path('spaces/<uuid:space_id>/documents/<uuid:pk>', documents.updates),
    path('spaces/<uuid:space_id>/documents/<uuid:pk>/versions', documents.versions),
    path('spaces/<uuid:space_id>/documents/<uuid:pk>/restore', documents.restore_document),
    path('spaces/<uuid:space_id>/documents/<uuid:pk>/readers', documents.readers),
    path('spaces/<uuid:space_id>/resources', resources.library),
    path('spaces/<uuid:space_id>/resources/<uuid:pk>', resources.change),
    path('spaces/<uuid:space_id>/resources/<uuid:pk>/content', resources.download),
    path('spaces/<uuid:space_id>/members', views.invite),
    path('spaces/<uuid:space_id>/members/<int:user_id>', views.remove),
    path('spaces/<uuid:space_id>/accept', views.accept),
    path('spaces/<uuid:space_id>/sheets', views.create_sheet),
    path('sheets/<uuid:sheet_id>', views.snapshot),
    path('sheets/<uuid:sheet_id>/presence', views.presence),
    path('sheets/<uuid:sheet_id>/operations', views.operations),
    path('sheets/<uuid:sheet_id>/revisions', views.revisions),
    path('sheets/<uuid:sheet_id>/snapshot', views.snapshot_at),
    path('sheets/<uuid:sheet_id>/restore', views.restore_sheet),
]
