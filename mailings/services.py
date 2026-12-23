from dataclasses import dataclass
from smtplib import SMTPException

from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Attempt, Mailing, MailingRun

FREQUENCY_DELTAS: dict[str, relativedelta] = {
    Mailing.Frequency.DAILY: relativedelta(days=1),
    Mailing.Frequency.WEEKLY: relativedelta(weeks=1),
    Mailing.Frequency.MONTHLY: relativedelta(months=1),
}


def compute_next_send_at(first_send_at, periodicity):
    now = timezone.now()

    if first_send_at >= now:
        return first_send_at

    delta = FREQUENCY_DELTAS[periodicity]
    next_send_at = first_send_at
    while next_send_at <= now:
        next_send_at += delta

    return next_send_at


@dataclass
class MailingRunReport:
    """Сводка результата одного вызова send_mailing."""

    sent_count: int = 0
    failed_count: int = 0


def send_mailing(pk: int) -> MailingRunReport:
    """Выполняет один цикл отправки рассылки."""

    now = timezone.now()

    with transaction.atomic():
        mailing = Mailing.objects.select_for_update().get(pk=pk)

        if mailing.status == Mailing.Status.FINISHED:
            return MailingRunReport()

        if now > mailing.end_send_at:
            mailing.status = Mailing.Status.FINISHED
            mailing.save(update_fields=["status"])
            return MailingRunReport()

        if now < mailing.next_send_at:
            return MailingRunReport()

        delta = FREQUENCY_DELTAS[mailing.periodicity]
        mailing.next_send_at += delta
        while mailing.next_send_at <= now:
            mailing.next_send_at += delta

        mailing.status = Mailing.Status.STARTED
        mailing.save(update_fields=["status", "next_send_at"])

        run = MailingRun.objects.create(mailing=mailing)

    attempts = []
    sent_count = 0
    failed_count = 0

    for client in mailing.clients.all():
        try:
            send_mail(
                mailing.message.subject,
                mailing.message.body,
                settings.EMAIL_HOST_USER,
                [client.email],
                fail_silently=False,
            )
        except (SMTPException, OSError) as e:
            failed_count += 1
            attempts.append(
                Attempt(
                    attempted_at=now,
                    status=Attempt.Status.FAILED,
                    answer=str(e),
                    mailing=mailing,
                    client=client,
                    run=run,
                )
            )
        else:
            sent_count += 1
            attempts.append(
                Attempt(
                    attempted_at=now,
                    status=Attempt.Status.SUCCESS,
                    answer="Письмо принято почтовым сервером",
                    mailing=mailing,
                    client=client,
                    run=run,
                )
            )

    Attempt.objects.bulk_create(attempts)
    cache.delete_many([f"run_attempts_{run.pk}", f"mailing_runs_{mailing.pk}"])

    if mailing.next_send_at > mailing.end_send_at:
        mailing.status = Mailing.Status.FINISHED
        mailing.save(update_fields=["status"])

    return MailingRunReport(sent_count=sent_count, failed_count=failed_count)


def get_due_mailing_ids() -> list[int]:
    """Id рассылок, которые нужно обработать: время отправки наступило
    или срок рассылки уже вышел."""
    now = timezone.now()
    return list(
        Mailing.objects.exclude(status=Mailing.Status.FINISHED)
        .filter(Q(next_send_at__lte=now) | Q(end_send_at__lt=now))
        .values_list("pk", flat=True)
    )


def process_mailings() -> list[MailingRunReport]:
    """Прогоняет через send_mailing не завершённе рассылки."""
    return [send_mailing(pk) for pk in get_due_mailing_ids()]
