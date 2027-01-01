from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.utils import timezone
from django.http import Http404
from django.urls import reverse
from django.core.paginator import Paginator
from django.utils.timezone import localtime, now  
from django.utils.timesince import timesince
from .models import Student, SMSRecipientLog
from .forms import StudentProfileForm
from results.models import Score
from attendance.models import Attendance
from assignments.models import Assignment, AssignmentSubmission 
from cbt.models import CBTExam, CBTSubmission 
from results.utils import portal_required
from django.utils import timezone
from django.db.models import Q
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from school_admin.forms import TeacherForm
from superadmin.forms import CreateAndAssignAdminForm 

from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET
from django.utils import timezone

from students.models import SMSRecipientLog

# ------------------------
# Helper Decorators
# ------------------------
def student_required(view_func):
    return user_passes_test(
        lambda u: hasattr(u, 'student_profile') or hasattr(u, 'student'),
        login_url='accounts:login'
    )(view_func)


# ------------------------
# Student Dashboard
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.utils.timezone import localtime, now as timezone_now
from assignments.models import Assignment, AssignmentSubmission
from django.utils import timezone
from django.contrib import messages
from results.utils import portal_required



@login_required
@student_required
def student_dashboard(request):

    student = getattr(request.user, 'student_profile', None) or getattr(request.user, 'student', None)

    if not student:
        return redirect("accounts:portal_selection")


    now = timezone.now()


    # ✅ Assignments
    


    # Current time for template status display
    now = timezone.now()


    # ✅ Assignments - show all assignments for student's class
    assignments = Assignment.objects.filter(
        classes=student.school_class
    ).distinct().order_by('-created_on')


    active_cbts = CBTExam.objects.filter(
        active=True,
        school_class=student.school_class,
        start_time__lte=now,
        end_time__gte=now
    ).order_by('start_time')


    upcoming_cbts = CBTExam.objects.filter(
        active=True,
        school_class=student.school_class,
        start_time__gt=now
    ).order_by('start_time')


    recent_results = CBTSubmission.objects.filter(
        student=student,
        completed_on__isnull=False
    ).order_by('-completed_on')[:5]


    context = {
        'student': student,
        'assignments': assignments,
        'recent_results': recent_results,
        'active_cbts': active_cbts,
        'upcoming_cbts': upcoming_cbts,
        'now': now,
    }

    return render(
        request,
        'students/student_dashboard.html',
        context
    )





# students/views.py
from notes.models import LessonNote  # import Note model

@login_required
@student_required
def notes_list(request):
    student = request.user.student_profile
    notes = LessonNote.objects.filter(
        classes=student.school_class,
        publish_date__lte=timezone.now().date()
    ).order_by('-publish_date')

    print(f"DEBUG: {notes.count()} notes found for {student.school_class}")
    for n in notes:
        print(f" - {n.title} ({n.publish_date}) for {[c.name for c in n.classes.all()]}")

    return render(request, 'students/notes.html', {
        'student': student,
        'notes': notes,
    })


@login_required
@student_required
def note_detail(request, pk):
    student = request.user.student_profile
    note = get_object_or_404(LessonNote, pk=pk, classes=student.school_class)
    return render(request, 'students/note_detail.html', {
        'student': student,
        'note': note,
    })





# ------------------------
# CBT List View
# ------------------------
@portal_required("cbt")
@login_required
@student_required
def cbt_list(request):
    student = getattr(request.user, 'student_profile', None) or getattr(request.user, 'student', None)
    exams = CBTExam.objects.all().order_by('-start_time')
    submissions = CBTSubmission.objects.filter(student=student)
    return render(request, 'students/cbt_list.html', {
        'student': student,
        'exams': exams,
        'submissions': submissions,
    })


# ------------------------
# Student Profile
# ------------------------
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse

@login_required
def profile_view(request):
    """
    Shared profile page for:

    - Students
    - Teachers
    - School Admins

    Password changing is handled here for all users.
    Profile editing uses the appropriate profile form.
    """

    user = request.user

    # =========================================================
    # DETERMINE USER TYPE
    # =========================================================

    student = getattr(
        user,
        "student_profile",
        None
    )

    teacher = getattr(
        user,
        "teacher_profile",
        None
    )

    school_admin = getattr(
        user,
        "school_admin_profile",
        None
    )

    # =========================================================
    # PASSWORD CHANGE
    # =========================================================

    if request.method == "POST":

        if request.POST.get("action") == "change_password":

            password_form = PasswordChangeForm(
                user,
                request.POST
            )

            if password_form.is_valid():

                updated_user = password_form.save()

                # Keep user logged in after password change.
                update_session_auth_hash(
                    request,
                    updated_user
                )

                if (
                    request.headers.get(
                        "x-requested-with"
                    ) == "XMLHttpRequest"
                    or
                    request.META.get(
                        "HTTP_X_REQUESTED_WITH"
                    ) == "XMLHttpRequest"
                ):

                    return JsonResponse({
                        "success": True,
                        "password_changed": True,
                        "message":
                            "Your password has been changed successfully."
                    })

                messages.success(
                    request,
                    "Your password has been changed successfully."
                )

                return redirect("profile")

            else:

                if (
                    request.headers.get(
                        "x-requested-with"
                    ) == "XMLHttpRequest"
                    or
                    request.META.get(
                        "HTTP_X_REQUESTED_WITH"
                    ) == "XMLHttpRequest"
                ):

                    return JsonResponse(
                        {
                            "success": False,
                            "password_changed": True,
                            "errors":
                                password_form.errors.get_json_data()
                        },
                        status=400
                    )

        # =====================================================
        # EDIT PROFILE
        # =====================================================

        else:

            # -------------------------------------------------
            # STUDENT
            # -------------------------------------------------

            if student:

                form = StudentProfileForm(
                    request.POST,
                    request.FILES,
                    instance=student
                )

                try:

                    if form.is_valid():

                        profile = form.save(
                            commit=False
                        )

                        # Clear/remove photo.
                        if (
                            request.POST.get(
                                "clear_photo"
                            ) == "1"
                        ):

                            if profile.photo:

                                profile.photo.delete(
                                    save=False
                                )

                            profile.photo = None

                        if not student:

                            profile.user = user

                        profile.save()

                        photo_url = (
                            profile.photo.url
                            if profile.photo
                            else ""
                        )

                        data = {
                            "success": True,
                            "dob": (
                                profile.dob.strftime(
                                    "%Y-%m-%d"
                                )
                                if profile.dob
                                else ""
                            ),
                            "gender": (
                                profile.get_gender_display()
                                if profile.gender
                                else ""
                            ),
                            "photo_url": photo_url,
                        }

                        if (
                            request.headers.get(
                                "x-requested-with"
                            ) == "XMLHttpRequest"
                            or
                            request.META.get(
                                "HTTP_X_REQUESTED_WITH"
                            ) == "XMLHttpRequest"
                        ):

                            return JsonResponse(data)

                        return render(
                            request,
                            "students/profile.html",
                            {
                                "student": profile,
                                "form": form,
                                "password_form":
                                    PasswordChangeForm(user),
                            }
                        )

                    else:

                        errors = (
                            form.errors.get_json_data()
                        )

                        if (
                            request.headers.get(
                                "x-requested-with"
                            ) == "XMLHttpRequest"
                            or
                            request.META.get(
                                "HTTP_X_REQUESTED_WITH"
                            ) == "XMLHttpRequest"
                        ):

                            return JsonResponse(
                                {
                                    "success": False,
                                    "errors": errors
                                },
                                status=400
                            )

                except Exception as e:

                    if (
                        request.headers.get(
                            "x-requested-with"
                        ) == "XMLHttpRequest"
                        or
                        request.META.get(
                            "HTTP_X_REQUESTED_WITH"
                        ) == "XMLHttpRequest"
                    ):

                        return JsonResponse(
                            {
                                "success": False,
                                "errors": {
                                    "__all__": [str(e)]
                                }
                            },
                            status=500
                        )

                    raise

            # -------------------------------------------------
            # TEACHER
            # -------------------------------------------------

            elif teacher:

                form = TeacherForm(
                    request.POST,
                    request.FILES,
                    instance=teacher,
                    is_edit=True,
                    school=teacher.school,
                    teacher_self_edit=True
                )

                if form.is_valid():

                    profile = form.save()

                    messages.success(
                        request,
                        "Your profile has been updated successfully."
                    )

                    if (
                        request.headers.get(
                            "x-requested-with"
                        ) == "XMLHttpRequest"
                        or
                        request.META.get(
                            "HTTP_X_REQUESTED_WITH"
                        ) == "XMLHttpRequest"
                    ):

                        return JsonResponse({
                            "success": True,
                            "message":
                                "Your profile has been updated successfully."
                        })

                    return redirect("profile")

                else:

                    if (
                        request.headers.get(
                            "x-requested-with"
                        ) == "XMLHttpRequest"
                        or
                        request.META.get(
                            "HTTP_X_REQUESTED_WITH"
                        ) == "XMLHttpRequest"
                    ):

                        return JsonResponse(
                            {
                                "success": False,
                                "errors":
                                    form.errors.get_json_data()
                            },
                            status=400
                        )

            # -------------------------------------------------
            # SCHOOL ADMIN
            # -------------------------------------------------

            elif school_admin:

                # Use the existing admin form for validation.
                form = CreateAndAssignAdminForm(
                    request.POST,
                    user=user
                )
                form.fields["school"].disabled = True

                if form.is_valid():

                    cleaned = form.cleaned_data

                    # -----------------------------------------
                    # UPDATE EXISTING USER
                    # -----------------------------------------

                    user.username = (
                        cleaned["username"]
                    )

                    user.first_name = (
                        cleaned["first_name"]
                    )

                    user.last_name = (
                        cleaned["last_name"]
                    )

                    user.email = (
                        cleaned.get(
                            "email",
                            ""
                        )
                    )

                    # -----------------------------------------
                    # PASSWORD
                    # -----------------------------------------

                    new_password = (
                        cleaned.get("password")
                    )

                    if new_password:

                        user.set_password(
                            new_password
                        )

                        update_session_auth_hash(
                            request,
                            user
                        )

                    # -----------------------------------------
                    # KEEP EXISTING SCHOOL
                    # -----------------------------------------

                    user.school = (
                        school_admin.school
                    )

                    user.role = "schooladmin"

                    user.save()

                    # Keep SchoolAdmin profile linked.
                    if school_admin.school:
                        school_admin.school = (
                            school_admin.school
                        )
                        school_admin.save()

                    messages.success(
                        request,
                        "Your profile has been updated successfully."
                    )

                    if (
                        request.headers.get(
                            "x-requested-with"
                        ) == "XMLHttpRequest"
                        or
                        request.META.get(
                            "HTTP_X_REQUESTED_WITH"
                        ) == "XMLHttpRequest"
                    ):

                        return JsonResponse({
                            "success": True,
                            "message":
                                "Your profile has been updated successfully."
                        })

                    return redirect("profile")

                else:

                    if (
                        request.headers.get(
                            "x-requested-with"
                        ) == "XMLHttpRequest"
                        or
                        request.META.get(
                            "HTTP_X_REQUESTED_WITH"
                        ) == "XMLHttpRequest"
                    ):

                        return JsonResponse(
                            {
                                "success": False,
                                "errors":
                                    form.errors.get_json_data()
                            },
                            status=400
                        )

            else:

                raise Http404(
                    "No profile is associated with this account."
                )

    # =========================================================
    # GET REQUEST
    # =========================================================

    else:

        if student:

            form = StudentProfileForm(
                instance=student
            )

        elif teacher:

            form = TeacherForm(
                instance=teacher,
                is_edit=True,
                school=teacher.school,
                teacher_self_edit=True
            )

        elif school_admin:

            form = CreateAndAssignAdminForm(
                user=user,
                initial={
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": user.email,
                    "school": school_admin.school,
                }
            )
            form.fields["school"].disabled = True

        else:

            raise Http404(
                "No profile is associated with this account."
            )

    # =========================================================
    # PASSWORD FORM
    # =========================================================

    password_form = PasswordChangeForm(user)

    # =========================================================
    # PROFILE TEMPLATE
    # =========================================================

    # Keep the existing student template for students.
    #
    # For teacher/admin, change these template names if you
    # already have dedicated profile templates.

    if student:

        template = "students/profile.html"

    elif teacher:

        template = "accounts/profile.html"

    elif school_admin:

        template = "accounts/profile.html"

    else:

        raise Http404(
            "No profile template available."
        )

    return render(
        request,
        template,
        {
            "student": student,
            "teacher": teacher,
            "school_admin": school_admin,
            "form": form,
            "password_form": password_form,
        }
    )



@student_required
def results_list(request):
    student = getattr(request.user, 'student_profile', None) or getattr(request.user, 'student', None)
    qs = Result.objects.filter(student=student).select_related('exam').order_by('-exam__date')
    return render(request, 'students/results_list.html', {'student': student, 'results': qs})

@student_required
def result_detail(request, pk):
    student = getattr(request.user, 'student_profile', None) or getattr(request.user, 'student', None)
    res = get_object_or_404(Result, pk=pk, student=student)
    res.compute()
    scores = Score.objects.filter(student=res.student, exam=res.exam).select_related('subject')
    affective = res.student and []
    psychomotor = res.student and []
    return render(request, 'students/result_detail.html', {
        'result': res,
        'scores': scores,
        'affective': affective,
        'psychomotor': psychomotor,
    })

@student_required
def download_pdf(request, pk):
    # redirect to results app pdf view (if available)
    try:
        return redirect(reverse('results:detail_pdf', kwargs={'pk': pk}))
    except Exception:
        raise Http404('PDF generation not available')

@student_required
def cumulative_view(request, session):
    student = getattr(request.user, 'student_profile', None) or getattr(request.user, 'student', None)
    data = compute_cumulative(student, session)
    return render(request, 'students/cumulative.html', {'student': student, 'data': data, 'session': session})




# students/views.py
from datetime import timedelta
from django.utils.timezone import now
from assignments.models import Assignment, AssignmentSubmission

@login_required
@student_required
def assignments_list(request):
    student = getattr(request.user, 'student_profile', None) or getattr(request.user, 'student', None)
    assignments = Assignment.objects.filter(
        published=True,
        classes=student.school_class
    ).order_by('-created_on')

    submissions = AssignmentSubmission.objects.filter(student=student)
    subs_map = {sub.assignment_id: sub for sub in submissions}

    # Prepare assignment details
    for a in assignments:
        sub = subs_map.get(a.id)
        a.submitted = bool(sub)
        a.submission = sub
        a.is_overdue = a.due_date and a.due_date < now()
        a.is_due_soon = a.due_date and not a.is_overdue and (a.due_date - now()).days <= 2

    a.time_left = (
        timesince(now(), a.due_date) + " left"
    if a.due_date and not a.is_overdue else ""
    )    

    return render(request, 'students/assignments.html', {
        'student': student,
        'assignments': assignments,
    })

@student_required
def attendance_report(request):
    student = getattr(request.user, 'student_profile', None) or getattr(request.user, 'student', None)
    records = AttendanceRecord.objects.filter(student=student).order_by('-date')[:200]
    total = records.count()
    present = records.filter(present=True).count()
    attendance_pct = (present/total*100) if total else None
    return render(request, 'students/attendance.html', {'records': records, 'attendance_pct': attendance_pct})

@student_required
def cbt_list(request):
    student = getattr(request.user, 'student_profile', None) or getattr(request.user, 'student', None)
    exams = CBTExam.objects.order_by('-start_time')
    results = CBTResult.objects.filter(student=student)
    return render(request, 'students/cbt_list.html', {'exams': exams, 'results': results})


from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from accounts.decorators import student_required


    

@login_required
@student_required
def student_result_dashboard(request):
    student = request.user.student_profile
    # Assuming you have a Result model
    results = student.cbtresult_set.all()  
    context = {'student': student, 'results': results}
    return render(request, 'accounts/student_result_dashboard.html', context)




from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone

from .models import Announcement
from .forms import AnnouncementForm


from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from django.db.models import Q

@portal_required("announcement")
@login_required
def announcement_list(request):

    school = request.user.school

    now = timezone.now()

    announcements = (
        Announcement.objects
        .filter(school=school)
        .select_related(
            "created_by"
        )
        .prefetch_related(
            "school_classes",
            "students"
        )
        .order_by("-publish_date")
    )

    active_count = announcements.filter(
        is_active=True
    ).filter(
        Q(expiry_date__isnull=True) |
        Q(expiry_date__gte=now)
    ).count()

    expired_count = announcements.filter(
        expiry_date__lt=now
    ).count()

    context = {
        "announcements": announcements,
        "active_count": active_count,
        "expired_count": expired_count,
        "now": now,
    }

    return render(
        request,
        "announcements/announcement_list.html",
        context,
    )


from django.contrib import messages
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required

from .forms import AnnouncementForm
from .models import Announcement

from students.services.tasks import process_announcement
from students.services.async_runner import run_async
from students.services.firebase_push import send_announcement_push
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.http import require_GET, require_POST

from students.models import DevicePushToken



@login_required
def announcement_create(request):

    school = request.user.school

    if request.method == "POST":

        form = AnnouncementForm(
            request.POST,
            school=school
        )

        if form.is_valid():

            announcement = form.save(commit=False)

            announcement.school = school

            announcement.created_by = request.user

            announcement.save()
            form.save_m2m()

            

            run_async(process_announcement, announcement)
            run_async(send_announcement_push,announcement.pk,)

            messages.success(
                request,
                "Announcement created and is being sent..."
            )

            return redirect(
                "students:announcement_list"
            )

    else:

        form = AnnouncementForm(
            school=school
        )

    return render(
        request,
        "announcements/announcement_form.html",
        {
            "form": form
        }
    )


@login_required
def announcement_update(request, pk):

    school = request.user.school

    announcement = get_object_or_404(
        Announcement,
        pk=pk,
        school=school
    )

    if request.method == "POST":

        form = AnnouncementForm(
            request.POST,
            instance=announcement,
            school=school
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Announcement updated successfully."
            )

            return redirect(
                "students:announcement_list"
            )

    else:

        form = AnnouncementForm(
            instance=announcement,
            school=school
        )

    return render(
        request,
        "announcements/announcement_form.html",
        {
            "form": form
        }
    )


@login_required
def announcement_delete(request, pk):
    school = request.user.school

    announcement = get_object_or_404(
        Announcement,
        pk=pk,
        school=school
    )

    if request.method == "POST":
        announcement.delete()
        messages.success(
            request,
            "Announcement deleted successfully."
        )
        return redirect("students:announcement_list")

    return render(
        request,
        "announcements/announcement_confirm_delete.html",
        {"announcement": announcement}
    )




from django.views.decorators.http import require_POST
from django.db import transaction



@login_required
@portal_required("announcement")
@require_POST
def announcement_bulk_delete(request):
    from django.db import transaction

    school = getattr(request.user, "school", None)

    if not school:
        messages.error(request, "Your account is not linked to a school.")
        return redirect("students:announcement_list")

    selected_ids = request.POST.getlist("announcement_ids")

    # On confirmation, IDs come from the confirmation form.
    if request.POST.get("confirm_delete") == "yes":
        valid_ids = set()

        for item in selected_ids[:500]:
            try:
                valid_ids.add(int(item))
            except (TypeError, ValueError):
                continue

        if not valid_ids:
            messages.warning(request, "No announcements were selected.")
            return redirect("students:announcement_list")

        with transaction.atomic():
            announcements = Announcement.objects.filter(
                school=school,
                pk__in=valid_ids
            )

            deleted_count = announcements.count()

            if deleted_count:
                announcements.delete()

        if deleted_count:
            messages.success(
                request,
                f"{deleted_count} announcement(s) deleted successfully."
            )
        else:
            messages.warning(
                request,
                "No matching announcements were found. They may already have been deleted."
            )

        return redirect("students:announcement_list")

    # Initial submission: show confirmation before deleting anything.
    valid_ids = set()

    for item in selected_ids[:500]:
        try:
            valid_ids.add(int(item))
        except (TypeError, ValueError):
            continue

    if not valid_ids:
        messages.warning(request, "Please select at least one announcement.")
        return redirect("students:announcement_list")

    announcements = Announcement.objects.filter(
        school=school,
        pk__in=valid_ids
    ).order_by("-publish_date")

    selected_count = announcements.count()

    if not selected_count:
        messages.warning(request, "No matching announcements were found.")
        return redirect("students:announcement_list")

    return render(
        request,
        "announcements/bulk_delete_result.html",
        {
            "announcements": announcements,
            "selected_count": selected_count,
            "selected_ids": list(announcements.values_list("pk", flat=True)),
        }
    )


import json

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
import logging
from django.db import transaction
from django.utils import timezone
from .models import MessageLog


@csrf_exempt
def whatsapp_webhook(request):

    if request.method == "GET":

        mode = request.GET.get("hub.mode")
        token = request.GET.get("hub.verify_token")
        challenge = request.GET.get("hub.challenge")

        if (
            mode == "subscribe"
            and token == settings.WHATSAPP_VERIFY_TOKEN
        ):
            print("WHATSAPP WEBHOOK VERIFIED")
            return HttpResponse(challenge)

        return HttpResponse("Forbidden", status=403)

    if request.method == "POST":

        try:
            body = json.loads(request.body)

            print("WHATSAPP WEBHOOK RECEIVED")

            for entry in body.get("entry", []):

                for change in entry.get("changes", []):

                    value = change.get("value", {})

                    # Preserve incoming message visibility.
                    for message in value.get("messages", []):
                        print("INCOMING WHATSAPP MESSAGE:", message)

                    # Process delivery status notifications.
                    for item in value.get("statuses", []):

                        message_id = item.get("id")
                        raw_status = item.get("status", "").lower()
                        recipient = item.get("recipient_id")

                        print(
                            "WHATSAPP STATUS:",
                            message_id,
                            raw_status,
                            recipient
                        )

                        if raw_status == "failed":
                            print(
                                "WHATSAPP FAILURE DETAILS:",
                                json.dumps(
                                    item.get("errors", []),
                                    indent=4,
                                    ensure_ascii=False
                                )
                            )

                        if not message_id:
                            continue

                        allowed_statuses = {
                            "sent",
                            "delivered",
                            "read",
                            "failed",
                        }

                        if raw_status not in allowed_statuses:
                            continue

                        with transaction.atomic():

                            log = (
                                MessageLog.objects
                                .select_for_update()
                                .filter(
                                    whatsapp_message_id=message_id,
                                    channel="whatsapp"
                                )
                                .first()
                            )

                            if not log:
                                print(
                                    "NO MESSAGE LOG FOUND FOR:",
                                    message_id
                                )
                                continue

                            # Preserve the most advanced successful
                            # delivery status if events arrive out of order.
                            status_order = {
                                "pending": 0,
                                "accepted": 1,
                                "sent": 2,
                                "delivered": 3,
                                "read": 4,
                                "failed": 5,
                            }

                            current_status = log.status

                            if current_status == "failed":
                                continue

                            if (
                                current_status in ("delivered", "read")
                                and raw_status == "failed"
                            ):
                                continue

                            if (
                                raw_status != "failed"
                                and status_order.get(raw_status, 0)
                                < status_order.get(current_status, 0)
                            ):
                                continue

                            now = timezone.now()

                            log.status = raw_status
                            log.status_updated_at = now

                            if raw_status == "sent":
                                log.sent_at = log.sent_at or now

                            elif raw_status == "delivered":
                                log.sent_at = log.sent_at or now
                                log.delivered_at = (
                                    log.delivered_at or now
                                )

                            elif raw_status == "read":
                                log.sent_at = log.sent_at or now
                                log.delivered_at = (
                                    log.delivered_at or now
                                )
                                log.read_at = log.read_at or now

                            elif raw_status == "failed":
                                log.failed_at = log.failed_at or now

                            # Preserve the full Meta status notification,
                            # including any error code or description.
                            previous_response = {}

                            try:
                                if log.response:
                                    previous_response = json.loads(log.response)
                            except (json.JSONDecodeError, TypeError):
                                previous_response = {
                                    "previous_response": log.response
                                }

                            previous_response["latest_webhook_status"] = item

                            log.response = json.dumps(
                                previous_response,
                                ensure_ascii=False
                            )

                            log.save()

                            print(
                                "MESSAGE LOG UPDATED:",
                                log.id,
                                log.status,
                                log.recipient
                            )

            return JsonResponse({"status": "ok"})

        except Exception:
            logging.exception("WHATSAPP WEBHOOK PROCESSING ERROR")

            return JsonResponse(
                {"status": "error"},
                status=500
            )

    return HttpResponse(status=405)

from django.http import JsonResponse




@login_required
def whatsapp_delivery_test(request):
    """
    Temporary WhatsApp delivery test.
    Restricted to administrators.
    """

    role = str(getattr(request.user, "role", "")).lower()

    if not (
        request.user.is_superuser
        or request.user.is_staff
        or role in ("superadmin", "schooladmin")
    ):
        return HttpResponse("Permission denied", status=403)

    result = None

    if request.method == "POST":

        phone = request.POST.get("phone", "").strip()

        if not phone:
            result = {
                "success": False,
                "response": "Please enter a WhatsApp number."
            }
        else:
            from students.services.whatsapp_service import (
                send_whatsapp_message
            )

            success, response = send_whatsapp_message(
                phone=phone,
                template_name="school_announcement",
                template_parameters=[
                    "TECHCENTER",
                    "Announcement",
                    "This is a TECHCENTER WhatsApp delivery test. Please reply TEST if received."
                ],
            )

            result = {
                "success": success,
                "response": response,
            }

    return render(
        request,
        "students/whatsapp_delivery_test.html",
        {"result": result}
    )


# =========================================================
# RUACH SMS DELIVERY RECEIPT WEBHOOK
# =========================================================

logger = logging.getLogger(__name__)


@csrf_exempt
@require_GET
def ruach_sms_delivery_webhook(request):

    message_id = request.GET.get("messageId", "").strip()
    status = request.GET.get("status", "").strip().upper()
    error_code = request.GET.get("errorCode", "").strip()
    short_message = request.GET.get("shortMessage", "").strip()

    if not message_id or not status:
        logger.warning("Ruach webhook received incomplete receipt.")
        return JsonResponse(
            {"received": False, "reason": "Missing messageId or status"},
            status=400,
        )

    sms_log = SMSRecipientLog.objects.filter(
        provider_message_id=message_id
    ).first()

    if not sms_log:
        logger.warning(
            "Ruach webhook received unknown message ID: %s",
            message_id,
        )

        return JsonResponse(
            {"received": True, "updated": False},
            status=200,
        )

    delivered_statuses = {
        "DELIVERED",
        "DELIVRD",
        "SUCCESS",
    }

    failed_statuses = {
        "FAILED",
        "UNDELIV",
        "REJECTED",
        "EXPIRED",
    }

    if status in delivered_statuses:

        sms_log.status = "delivered"
        sms_log.delivered_at = timezone.now()
        sms_log.failure_reason = ""

    elif status in failed_statuses:

        sms_log.status = "failed"
        sms_log.failure_reason = (
            f"Ruach status: {status}. "
            f"Error: {error_code}. "
            f"Details: {short_message}"
        )

    else:

        logger.info(
            "Ruach SMS receipt has non-final status %s for %s",
            status,
            message_id,
        )

        return JsonResponse(
            {"received": True, "updated": False},
            status=200,
        )

    sms_log.save(
        update_fields=[
            "status",
            "delivered_at",
            "failure_reason",
        ]
    )

    logger.info(
        "Ruach SMS receipt updated: %s -> %s",
        message_id,
        sms_log.status,
    )

    return JsonResponse(
        {"received": True, "updated": True},
        status=200,
    )



@login_required
def load_students_by_class(
    request
):

    class_ids = request.GET.get(
        "class_ids",
        ""
    ).split(",")

    students = Student.objects.filter(
        school_class_id__in=class_ids
    ).select_related(
        "user"
    )

    data = []

    for s in students:

        data.append({
            "id": s.id,
            "name": s.full_name()
        })

    return JsonResponse({
        "students": data
    })


from django.shortcuts import render, get_object_or_404
from students.models import Student

def student_verify(request, student_uuid):

    student = get_object_or_404(
        Student,
        student_uuid=student_uuid,
        is_active=True
    )

    return render(
        request,
        "students/student_verify.html",
        {
            "student": student,
            "school": student.school,
        }
    )

from results.utils import generate_student_qr
from accounts.decorators import school_admin_or_superadmin_required
from accounts.models import School

@login_required
@school_admin_or_superadmin_required
def student_id_card(
    request,
    school_id,
    student_id
):

    school = get_object_or_404(
        School,
        id=school_id
    )

    student = get_object_or_404(
        Student,
        id=student_id,
        school=school
    )

    qr_data_uri = generate_student_qr(student)

    return render(
        request,
        "students/id_card.html",
        {
            "student": student,
            "school": school,
            "qr_data_uri": qr_data_uri,
        }
    )


from django.shortcuts import get_object_or_404, render
from students.models import Student, SchoolClass
from accounts.models import School

@login_required
@school_admin_or_superadmin_required
def class_id_cards(
    request,
    school_id,
    class_id
):

    school = get_object_or_404(
        School,
        id=school_id
    )

    school_class = get_object_or_404(
        SchoolClass,
        id=class_id,
        school=school
    )

    students = Student.objects.filter(
        school=school,
        school_class=school_class,
        is_active=True
    ).select_related(
        "user",
        "school_class"
    ).order_by(
        "user__first_name",
        "user__last_name"
    )

    cards = []

    for student in students:

        cards.append({
            "student": student,
            "qr": generate_student_qr(student)
        })

    return render(
        request,
        "students/class_id_cards.html",
        {
            "school": school,
            "school_class": school_class,
            "cards": cards,
        }
    )  

@require_GET
@login_required
def push_csrf_token(request):
    """
    Return a CSRF token to the authenticated WebView.
    Django will also set its CSRF cookie when required.
    """

    return JsonResponse({
        "csrfToken": get_token(request),
    })


@require_POST
@login_required
def register_push_device(request):
    """
    Associate the Firebase token with the currently
    authenticated Django user.
    """

    if not request.user.is_active:
        return JsonResponse(
            {"error": "Account is inactive."},
            status=403,
        )

    try:
        payload = json.loads(
            request.body.decode("utf-8")
        )
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"error": "Invalid JSON."},
            status=400,
        )

    token = payload.get("token")

    if not isinstance(token, str):
        return JsonResponse(
            {"error": "A valid Firebase token is required."},
            status=400,
        )

    token = token.strip()

    if not token or len(token) > 4096:
        return JsonResponse(
            {"error": "Invalid Firebase token."},
            status=400,
        )

    # If the same device previously belonged to another
    # logged-in user, associate it with the current user.
    DevicePushToken.objects.update_or_create(
        token=token,
        defaults={
            "user": request.user,
            "school": getattr(
                request.user,
                "school",
                None,
            ),
            "is_active": True,
        },
    )

    return JsonResponse({
        "success": True,
        "message": "Push device registered.",
    })      


import json
import re

from decimal import Decimal
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.db.models import Q

from students.models import Student
from finance.models import SMSWallet
from students.services.sms_billing import calculate_sms_segments


SMS_CREDITS_PER_SEGMENT = 28


@login_required
@require_POST
def sms_credit_estimate(request):

    school = getattr(request.user, "school", None)

    if not school:
        return JsonResponse(
            {"error": "Your account is not linked to a school."},
            status=403
        )

    authorized = (
        getattr(request.user, "is_superadmin", False)
        or getattr(request.user, "is_schooladmin", False)
        or getattr(request.user, "is_accountant_user", False)
        or "accountant" in getattr(request.user, "roles", [])
    )

    if not authorized:
        return JsonResponse(
            {"error": "Not authorised."},
            status=403
        )

    try:
        payload = json.loads(request.body)

    except (json.JSONDecodeError, TypeError):
        return JsonResponse(
            {"error": "Invalid request."},
            status=400
        )

    message = str(payload.get("message", "")).strip()

    targets = payload.get("targets", [])
    class_ids = payload.get("class_ids", [])
    student_ids = payload.get("student_ids", [])

    if not isinstance(targets, list):
        targets = []

    if not isinstance(class_ids, list):
        class_ids = []

    if not isinstance(student_ids, list):
        student_ids = []

    segments = calculate_sms_segments(message)

    if not message or segments == 0:
        return JsonResponse({
            "recipients": 0,
            "segments": 0,
            "credits_required": 0,
            "available_credits": 0,
            "remaining_credits": 0,
            "sufficient": True,
        })

    students = Student.objects.filter(
        school=school,
        is_active=True,
        parent_sms_opt_in=True,
    ).exclude(
        parent_phone__isnull=True
    ).exclude(
        parent_phone=""
    )

    if "all" in targets:

        recipients = students

    else:

        filters = Q()

        if "class" in targets and class_ids:

            filters |= Q(
                school_class__in=class_ids
            )

        if "student" in targets and student_ids:

            filters |= Q(
                id__in=student_ids
            )

        if filters:

            recipients = students.filter(filters).distinct()

        else:

            recipients = students.none()

    # Count only guardians with usable phone numbers.
    recipient_count = 0

    for phone in recipients.values_list(
        "parent_phone",
        flat=True
    ):

        digits = re.sub(r"\D", "", str(phone or ""))

        if 10 <= len(digits) <= 15:
            recipient_count += 1

    credits_required = (
        recipient_count
        * segments
        * SMS_CREDITS_PER_SEGMENT
    )

    wallet, _ = SMSWallet.objects.get_or_create(
        school=school
    )

    available_credits = int(
        wallet.available_balance * Decimal("4")
    )

    remaining_credits = (
        available_credits - credits_required
    )

    return JsonResponse({
        "recipients": recipient_count,
        "segments": segments,
        "credits_required": credits_required,
        "available_credits": available_credits,
        "remaining_credits": remaining_credits,
        "sufficient": remaining_credits >= 0,
    })


from django.contrib import messages
from django.shortcuts import redirect
from students.services.paynex_sms import reconcile_paynex_sms


@login_required
def sms_delivery_history(request):
    user = request.user
    role = str(getattr(user, "role", "")).lower()

    is_superadmin = (
        user.is_superuser
        or role == "superadmin"
        or getattr(user, "is_superadmin", False)
    )

    is_schooladmin = (
        role == "schooladmin"
        or getattr(user, "is_schooladmin", False)
        or hasattr(user, "school_admin_profile")
    )

    if not (is_superadmin or is_schooladmin):
        return HttpResponse("Permission denied.", status=403)

    school = None

    if not is_superadmin:
        school = getattr(user, "school", None)

        if not school:
            school_admin = getattr(
                user,
                "school_admin_profile",
                None,
            )
            school = school_admin.school if school_admin else None

        if not school:
            return HttpResponse(
                "Your account is not linked to a school.",
                status=403,
            )

    # Base queryset is always restricted to the user's permitted schools.
    base_logs = SMSRecipientLog.objects.select_related(
        "school",
        "announcement",
        "student",
    )

    if not is_superadmin:
        base_logs = base_logs.filter(school=school)

    # Reconcile submitted SMS only when the administrator explicitly clicks.
    if (
        request.method == "POST"
        and request.POST.get("action") == "reconcile"
    ):
        submitted_logs = base_logs.filter(
            status="submitted"
        ).order_by("created_at")

        total_submitted = submitted_logs.count()
        batch = list(submitted_logs[:50])

        delivered_count = 0
        failed_count = 0
        still_submitted_count = 0
        error_count = 0

        for log in batch:
            try:
                reconcile_paynex_sms(log)
                log.refresh_from_db()

                if log.status == "delivered":
                    delivered_count += 1
                elif log.status == "failed":
                    failed_count += 1
                elif log.status == "submitted":
                    still_submitted_count += 1

            except Exception:
                error_count += 1

        messages.success(
            request,
            f"Reconciliation checked {len(batch)} SMS records. "
            f"Delivered: {delivered_count}; "
            f"Failed: {failed_count}; "
            f"Still awaiting confirmation: {still_submitted_count}; "
            f"Errors: {error_count}.",
        )

        if total_submitted > 50:
            messages.info(
                request,
                f"There are {total_submitted - 50} more submitted "
                "SMS records. Click Reconcile Pending SMS again "
                "to process the next batch.",
            )

        return redirect(request.get_full_path())

    logs = base_logs

    search = request.GET.get("q", "").strip()

    if search:
        logs = logs.filter(
            Q(recipient_phone__icontains=search)
            | Q(announcement__title__icontains=search)
            | Q(provider_message_id__icontains=search)
        )

    status_filter = request.GET.get("status", "").strip()

    valid_statuses = [
        choice[0]
        for choice in SMSRecipientLog.STATUS_CHOICES
    ]

    if status_filter in valid_statuses:
        logs = logs.filter(status=status_filter)

    logs = logs.order_by("-created_at")

    # Summary counts are independent of the selected status filter.
    summary_logs = base_logs

    if search:
        summary_logs = summary_logs.filter(
            Q(recipient_phone__icontains=search)
            | Q(announcement__title__icontains=search)
            | Q(provider_message_id__icontains=search)
        )

    summary = {
        "total": summary_logs.count(),
        "pending": summary_logs.filter(status="pending").count(),
        "submitted": summary_logs.filter(status="submitted").count(),
        "delivered": summary_logs.filter(status="delivered").count(),
        "failed": summary_logs.filter(status="failed").count(),
    }

    paginator = Paginator(logs, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "announcements/sms_delivery_history.html",
        {
            "logs": page_obj,
            "page_obj": page_obj,
            "summary": summary,
            "search": search,
            "status_filter": status_filter,
            "is_superadmin": is_superadmin,
        },
    )