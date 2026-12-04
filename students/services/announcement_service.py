
from django.db.models import Q
from students.models import Student


def get_announcement_recipients(announcement):

    students = Student.objects.filter(
        school=announcement.school,
        is_active=True
    )

    targets = announcement.targets or []

    if "all" in targets:
        return students.distinct()

    filters = Q()

    if "class" in targets:
        filters |= Q(
            school_class__in=announcement.school_classes.all()
        )

    if "student" in targets:
        filters |= Q(
            id__in=announcement.students.values_list(
                "id",
                flat=True
            )
        )

    # Do not accidentally send teacher-only or untargeted
    # announcements to every student.
    if not filters:
        return students.none()

    return students.filter(filters).distinct()
