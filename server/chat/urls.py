from django.urls import path

from . import views

urlpatterns = [
    path('users', views.users),
    path('friends', views.friends),
    path('friends/requests', views.requests),
    path('friends/requests/<int:pk>/<str:action>', views.respond),
    path('conversations', views.conversations),
    path('conversations/<int:pk>/members', views.members),
    path('conversations/<int:pk>/messages', views.messages),
    path('messages/<int:pk>/attachment', views.message_attachment),
    path('messages/<int:pk>/transfer', views.attachment_transfer),
]
