from django.contrib.auth.mixins import UserPassesTestMixin
from django.http import HttpRequest
from django.views.generic.detail import SingleObjectMixin


class OwnerRequiredMixin(UserPassesTestMixin, SingleObjectMixin):
    request: HttpRequest

    def test_func(self) -> bool:
        return self.get_object().owner == self.request.user


class ManagersRequiredMixin(UserPassesTestMixin):
    request: HttpRequest

    def test_func(self) -> bool:
        return self.request.user.groups.filter(name="managers").exists()
