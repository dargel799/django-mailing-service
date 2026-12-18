from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView

from users.forms import UserCreateForm
from users.models import User
from users.services import send_confirmation_email


class RegisterView(CreateView):
    model = User
    form_class = UserCreateForm
    success_url = reverse_lazy("users:login")

    def form_valid(self, form):
        """Создаёт неактивного пользователя и отправляет письмо для подтверждения почты."""
        form.instance.is_active = False
        form.instance.generate_confirmation_token()
        response = super().form_valid(form)
        send_confirmation_email(form.instance)
        return response


def confirm_email(request, token):
    """Подтверждает почту пользователя по токену из письма и активирует его аккаунт."""
    user = get_object_or_404(User, token=token)
    if not user.is_token_valid():
        return render(request, "users/token_expired.html", {"token": token}, status=400)
    user.confirm()
    return redirect("users:login")


@require_POST
def new_try_confirm_email(request, token):
    """Создаёт новую ссылку для подтверждения почты и отправляет письмо."""
    user = get_object_or_404(User, token=token, is_active=False)
    user.generate_confirmation_token()
    user.save(update_fields=["token", "token_created_at"])
    send_confirmation_email(user=user)
    messages.success(request, "Мы отправили новое письмо. Проверьте почту.")
    return redirect("users:login")
