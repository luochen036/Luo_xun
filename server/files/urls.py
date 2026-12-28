from django.urls import path

from . import views

urlpatterns = [
    path('files/uploads', views.create_upload),
    path('files/uploads/<uuid:upload_id>', views.upload_status),
    path('files/uploads/<uuid:upload_id>/chunks/<int:index>', views.put_chunk),
    path('files/uploads/<uuid:upload_id>/complete', views.complete),
    path('files/<uuid:file_id>/content', views.content),
    path('transfers', views.transfers),
    path('transfers/<uuid:transfer_id>/verification', views.verification),
]
