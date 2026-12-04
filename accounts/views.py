from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import (
    authenticate,
    login,
    logout,
    get_user_model,
)
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.urls import reverse, NoReverseMatch
from django.utils import timezone
from django.http import JsonResponse
from students.services.announcement_service import get_announcement_recipients

from students.models import Announcement, Student
from .models import School, ContactMessage, DemoBooking, Subscriber
from .contact_email import send_contact_email
from .demo_email import send_demo_notification

import time
from django.db.models import Q


@login_required
def portal_selection(request):
    user = request.user

    if getattr(user, 'is_deleted', False):
        logout(request)
        messages.error(request, "Your account has been deleted.")
        return redirect('accounts:login')

    # Ensure role profiles exist
    if user.role == 'teacher' and not hasattr(user, 'teacher_profile'):
        logout(request)
        messages.error(request, "Your profile is missing. Contact admin.")
        return redirect('accounts:login')

    if user.role == 'student' and not hasattr(user, 'student_profile'):
        logout(request)
        messages.error(request, "Your profile is missing. Contact admin.")
        return redirect('accounts:login')

    if user.role == 'schooladmin' and not hasattr(user, 'school_admin_profile'):
        logout(request)
        messages.error(request, "Your profile is missing. Contact admin.")
        return redirect('accounts:login')

    roles = []

    if hasattr(user, 'teacher_profile') or user.role == 'teacher':
        roles.append('teacher')

    if hasattr(user, 'student_profile') or user.role == 'student':
        roles.append('student')

    if user.role == 'schooladmin':
        roles.append('schooladmin')

    if user.role == 'superadmin':
        roles.append('superadmin')

    if user.role == 'accountant':
        roles.append('accountant')

    # =====================================================
    # STUDENT-SPECIFIC PORTAL ANNOUNCEMENTS
    # =====================================================

    announcements = []
    announcement_notifications = []

    if user.role == 'student':
        student = user.student_profile
        now = timezone.now()

        active_announcements = Announcement.objects.filter(
            school=student.school,
            is_active=True,
            publish_date__lte=now,
            send_channels__contains=["portal"]
        ).filter(
            Q(expiry_date__isnull=True) | Q(expiry_date__gte=now)
        ).order_by('-publish_date')

        for announcement in active_announcements:

            # Respect the existing school/class/student targeting rules.
            recipients = get_announcement_recipients(announcement)

            if not recipients.filter(pk=student.pk).exists():
                continue

            announcements.append(announcement)

            announcement_notifications.append({
                "id": f"announcement-{announcement.pk}",
                "title": announcement.title,
                "message": announcement.message,
                "date": announcement.publish_date.isoformat(),
                "type": "announcement",
                "url": ""
            })

    context = {
        'roles': roles,
        'school': getattr(user, 'school', None),
        'announcements': announcements,
        'announcement_notifications': announcement_notifications,
    }

    return render(
        request,
        'accounts/portal_selection.html',
        context
    )


    
     

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from students.models import Student



def login_view(request):
    if request.user.is_authenticated:
        return redirect('accounts:portal_selection')

    if request.method == "POST":

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        UserModel = get_user_model()

        # =========================================================
        # CHECK USERNAME
        # =========================================================

        matching_users = UserModel.objects.filter(
            username=username
        )

        user_count = matching_users.count()

        # ---------------------------------------------------------
        # Duplicate username protection
        # ---------------------------------------------------------
        if user_count > 1:
            messages.error(
                request,
                "Multiple accounts were found for this username. "
                "Please contact your administrator."
            )
            return redirect("accounts:login")

        # ---------------------------------------------------------
        # Username does not exist
        # ---------------------------------------------------------
        if user_count == 0:
            messages.error(
                request,
                "Invalid username or password."
            )
            return redirect("accounts:login")

        user_record = matching_users.first()

        # =========================================================
        # ACCOUNT STATUS
        # =========================================================

        # User.is_active is now the main login status
        if not user_record.is_active:
            messages.error(
                request,
                "Your account has been deactivated. "
                "Please contact your school administrator."
            )
            return redirect("accounts:login")

        # Deleted accounts remain blocked
        if getattr(user_record, "is_deleted", False):
            messages.error(
                request,
                "This account has been deleted. Contact admin."
            )
            return redirect("accounts:login")

        # =========================================================
        # AUTHENTICATE PASSWORD
        # =========================================================

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is None:
            messages.error(
                request,
                "Invalid username or password."
            )
            return redirect("accounts:login")

        # =========================================================
        # ROLE PROFILE CHECKS
        # =========================================================

        # Teacher
        if user.role == "teacher":

            if not hasattr(user, "teacher_profile"):
                messages.error(
                    request,
                    "Your teacher profile is missing. "
                    "Please contact your administrator."
                )
                return redirect("accounts:login")

        # Student
        if user.role == "student":

            try:
                student = user.student_profile

            except Student.DoesNotExist:

                messages.error(
                    request,
                    "Student profile is missing. "
                    "Please contact administrator."
                )
                return redirect("accounts:login")

            # Keep the existing Student-level status check
            if not student.is_active:

                messages.error(
                    request,
                    "Your student account has been deactivated. "
                    "Please contact your school administrator."
                )
                return redirect("accounts:login")

        # School Admin
        if user.role == "schooladmin":

            if not hasattr(user, "school_admin_profile"):

                messages.error(
                    request,
                    "Your school administrator profile is missing. "
                    "Please contact admin."
                )
                return redirect("accounts:login")

        # =========================================================
        # LOGIN
        # =========================================================

        login(request, user)

        return redirect(
            "accounts:portal_selection"
        )

    return render(
        request,
        "accounts/login.html"
    )



@login_required
def logout_view(request):
    """Logs the user out and sends them to login page"""
    logout(request)
    return redirect('accounts:login')



def home(request):
    return render(request, 'accounts/home.html')

def about(request):
    return render(request, 'accounts/about.html')

def contact(request):
    return render(request, 'accounts/contact.html')

def help(request):
    return render(request, 'accounts/help.html')    





from django.shortcuts import redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from .models import School
from django.urls import reverse, NoReverseMatch

@login_required
def open_portal(request, school_id, portal):
    """
    Open any portal (students, teachers, results, CBT, notes, assignments, attendance)
    for a specific school. Super Admin can access all schools. School Admin only their school.
    """
    school = get_object_or_404(School, id=school_id)
    user = request.user

    # -----------------------------
    # Role-based access
    # -----------------------------
    if getattr(user, 'is_superadmin', False):
        pass  # full access
    elif getattr(user, 'is_schooladmin', False):
        if getattr(user, 'school_id', None) != school.id:
            raise PermissionDenied("You cannot access this school.")
    else:
        raise PermissionDenied("You cannot access this portal.")

    # -----------------------------
    # Portal map
    # -----------------------------
    portal_map = {
        'students': 'students:student_dashboard',          # dashboard/list for admin
        'teachers': 'teachers:teacher_dashboard',
        'results': 'results:dashboard',
        'cbt': 'cbt:dashboard',
        'notes': 'notes:dashboard',
        'assignments': 'assignments:dashboard',
        'attendance': 'attendance:dashboard',
    }

    if portal not in portal_map:
        raise PermissionDenied("Invalid portal requested.")

    url_name = portal_map[portal]

    # -----------------------------
    # Redirect based on role
    # -----------------------------
    try:
        if portal == 'students' and (user.is_superadmin or user.is_schooladmin):
            # Admin view of students with school_id
            return redirect(url_name, school_id=school.id)
        elif portal == 'teachers' and (user.is_superadmin or user.is_schooladmin):
            # Admin view of teachers
            return redirect(url_name, school_id=school.id)
        else:
            # Student or other portals
            return redirect(url_name)
    except NoReverseMatch:
        return redirect(url_name)


from django.shortcuts import render, redirect
from django.core.mail import send_mail
from django.conf import settings
from django.contrib import messages
from .models import ContactMessage


from django.shortcuts import render, redirect
from django.contrib import messages

from .models import ContactMessage
from .contact_email import send_contact_email


def contact_us(request):

    if request.method == "POST":

        name = request.POST.get(
            "name",
            ""
        ).strip()

        email = request.POST.get(
            "email",
            ""
        ).strip()

        subject = request.POST.get(
            "subject",
            ""
        ).strip()

        message_text = request.POST.get(
            "message",
            ""
        ).strip()

        # Save first
        msg = ContactMessage.objects.create(
            name=name,
            email=email,
            subject=subject,
            message=message_text,
        )

        # Send via Brevo
        success, response = send_contact_email(
            name,
            email,
            subject,
            message_text
        )

        # Track result
        msg.email_sent = success
        msg.email_response = str(response)
        msg.save()

        print(
            "CONTACT EMAIL:",
            success,
            response
        )

        if success:

            messages.success(
                request,
                "Your message has been sent successfully."
            )

        else:

            messages.warning(
                request,
                "Message received but email delivery failed."
            )

        return redirect(
            "accounts:contact_us"
        )

    return render(
        request,
        "accounts/contact.html"
    )



import time
from django.http import JsonResponse

def keep_alive(request):
    if request.user.is_authenticated:
        request.session['last_activity'] = time.time()
    return JsonResponse({"status": "ok"})


from .models import DemoBooking
from .demo_email import send_demo_notification


def book_demo(request):

    if request.method == "POST":

        school_name = request.POST.get(
            "school_name"
        )

        contact_person = request.POST.get(
            "contact_person"
        )

        email = request.POST.get(
            "email"
        )

        phone = request.POST.get(
            "phone"
        )

        population = request.POST.get(
            "student_population"
        )

        message = request.POST.get(
            "message"
        )

        demo = DemoBooking.objects.create(
            school_name=school_name,
            contact_person=contact_person,
            email=email,
            phone=phone,
            student_population=population,
            message=message,
        )

        success, response = send_demo_notification(
            school_name,
            contact_person,
            email,
            phone,
            population,
            message
        )

        demo.email_sent = success
        demo.save()

        if success:
            messages.success(
                request,
                "Demo request submitted."
            )
        else:
            messages.warning(
                request,
                "Request saved but email failed."
            )

        return redirect(
            "accounts:book_demo"
        )

    return render(
        request,
        "accounts/book_demo.html"
    )    


from .models import Subscriber


def subscribe(request):

    if request.method == "POST":

        email = request.POST.get(
            "email"
        ).strip()

        Subscriber.objects.get_or_create(
            email=email
        )

        messages.success(
            request,
            "Subscription successful."
        )

        return redirect(
            "accounts:subscribe"
        )

    return render(
        request,
        "accounts/subscribe.html"
    )



def privacy_policy(request):
    return render(request, 'accounts/privacy_policy.html')

def terms_of_service(request):
    return render(request, 'accounts/terms_of_service.html')

def data_deletion(request):
    return render(request, 'accounts/data_deletion.html')



