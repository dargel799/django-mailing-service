import os

from django.core.management.base import BaseCommand

from users.models import User


class Command(BaseCommand):
    help = "Создает супер юзера"

    def handle(self, *args, **options):
        user = User(
            full_name="admin",
            email=os.environ["ADMIN_EMAIL"],
            is_active=True,
            is_staff=True,
            is_superuser=True,
        )
        user.set_password(os.environ["ADMIN_PASSWORD"])
        user.save()
