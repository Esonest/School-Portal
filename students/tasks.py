from celery import shared_task


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def process_announcement_task(self, announcement_id):
    from students.models import Announcement
    from students.services.tasks import process_announcement

    try:
        announcement = Announcement.objects.get(
            pk=announcement_id
        )

        process_announcement(announcement)

    except Announcement.DoesNotExist:
        return {
            "success": False,
            "message": "Announcement does not exist.",
        }

    except Exception as exc:
        raise self.retry(exc=exc)

    return {
        "success": True,
        "announcement_id": announcement_id,
    }