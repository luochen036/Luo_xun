from django.db import models


class Login(models.Model):
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    expires = models.DateTimeField()
