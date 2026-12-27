from django.shortcuts import render
from django.contrib.auth.decorators import login_required, user_passes_test
from accounts.models import School, User, SchoolAdmin
from attendance.models import Attendance
from students.models import Announcement
from results.models import ClassScoreSetting, ClassSubjectTeacher, Subject, GradeSetting
from finance.models import SchoolTermSetting
from django.shortcuts import get_object_or_404
from results.utils import SESSION_CHOICES, normalize_latex, portal_required
from superadmin.views import class_create, class_edit, class_delete, subject_create, subject_edit, subject_delete 

import os
import re
import json
import tempfile
from django.core.paginator import Paginator

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter

from datetime import datetime, date

from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db import transaction

from docx import Document
from openpyxl import load_workbook
import pdfplumber
from PIL import Image
import pytesseract

from .forms import (
    StudentCreateForm,
    generate_student_credentials,
)

# Permission checks
def is_superadmin(user):
    return user.role == 'superadmin'

def is_schooladmin(user):
    return user.role == 'schooladmin'


# ==========================================================
# BULK STUDENT DOCUMENT EXTRACTION
# ==========================================================

STUDENT_FIELD_ALIASES = {
    "first_name": [
        "first name", "firstname", "given name"
    ],
    "last_name": [
        "last name", "lastname", "surname", "family name"
    ],
    "email": [
        "email",
        "email address",
        "account email"
    ],

    "student_email": [
        "student email",
        "personal email"
    ],
    "gender": [
        "gender", "sex"
    ],
    "dob": [
        "dob", "date of birth", "birth date"
    ],
    "parent_name": [
        "parent name", "guardian name", "father/mother name"
    ],
    "parent_email": [
        "parent email", "guardian email"
    ],
    "parent_phone": [
        "parent phone", "guardian phone", "phone number"
    ],
    
    "school_class": [
        "class", "school class", "grade", "level"
    ],
}


def normalize_header(value):
    return re.sub(
        r"[^a-z0-9]+",
        " ",
        str(value or "").lower()
    ).strip()


def map_student_columns(headers):

    mapping = {}

    for index, header in enumerate(headers):

        normalized = normalize_header(header)

        for field, aliases in STUDENT_FIELD_ALIASES.items():

            if normalized in [
                normalize_header(alias) for alias in aliases
            ]:

                mapping[field] = index
                break

    return mapping



def clean_student_record(row):

    cleaned = {}

    for key, value in row.items():

        # Handle empty values.
        if value is None:
            cleaned[key] = ""
            continue

        # Normalize dates, including actual Excel date objects.
        if key == "dob":

            if isinstance(value, datetime):
                cleaned[key] = value.strftime("%Y-%m-%d")
                continue

            if isinstance(value, date):
                cleaned[key] = value.strftime("%Y-%m-%d")
                continue

            value = str(value).strip()

            if not value:
                cleaned[key] = ""
                continue

            parsed_date = None

            # Nigerian date formats first: DD/MM/YYYY.
            date_formats = [
                "%d/%m/%Y",
                "%d-%m-%Y",
                "%d.%m.%Y",
                "%d/%m/%y",
                "%d-%m-%y",
                "%d %b %Y",
                "%d %B %Y",

                # ISO date formats.
                "%Y-%m-%d",
                "%Y/%m/%d",

                # US formats, only used when unambiguous.
                "%m/%d/%Y",
                "%m-%d-%Y",
            ]

            for fmt in date_formats:

                try:
                    parsed_date = datetime.strptime(
                        value,
                        fmt
                    )
                    break

                except ValueError:
                    continue

            if parsed_date:
                cleaned[key] = parsed_date.strftime("%Y-%m-%d")
            else:
                # Preserve unrecognized input for manual correction.
                cleaned[key] = value

            continue

        # Convert other values to strings.
        value = str(value).strip()

        if key == "gender":

            gender = value.lower()

            if gender in ["male", "m"]:
                value = "M"

            elif gender in ["female", "f"]:
                value = "F"

        cleaned[key] = value

    return cleaned



def extract_table_records(rows):

    if not rows or len(rows) < 2:
        return []

    headers = rows[0]

    mapping = map_student_columns(headers)

    if "first_name" not in mapping:
        return []

    records = []

    for row in rows[1:]:

        if not row:
            continue

        record = {}

        for field, index in mapping.items():

            if index < len(row):
                record[field] = row[index]

        record = clean_student_record(record)

        if record.get("first_name") or record.get("last_name"):
            records.append(record)

    return records


def extract_word(file_path):

    document = Document(file_path)

    records = []

    # Extract tables first.
    for table in document.tables:

        rows = [
            [cell.text.strip() for cell in row.cells]
            for row in table.rows
        ]

        records.extend(extract_table_records(rows))

    if records:
        return records

    # Extract paragraphs as a fallback.
    text = "\n".join(
        paragraph.text for paragraph in document.paragraphs
    )

    return extract_text_records(text)



def extract_excel(file_path):

    workbook = load_workbook(
        file_path,
        read_only=True,
        data_only=True
    )

    records = []

    try:
        for sheet in workbook.worksheets:

            # Prevent Excel formatting from forcing millions of
            # unnecessary rows or columns to be processed.
            max_rows = min(sheet.max_row or 0, 5000)
            max_columns = min(sheet.max_column or 0, 50)

            if max_rows == 0 or max_columns == 0:
                continue

            rows = []

            for row in sheet.iter_rows(
                min_row=1,
                max_row=max_rows,
                min_col=1,
                max_col=max_columns,
                values_only=True
            ):
                rows.append(row)

            if not rows:
                continue

            extracted = extract_table_records(rows)

            if extracted:
                records.extend(extracted)

            # The system accepts a maximum of 300 students.
            if len(records) > 300:
                break

    finally:
        workbook.close()

    return records



def extract_pdf(file_path):

    text = ""

    with pdfplumber.open(file_path) as pdf:

        for page in pdf.pages:

            text += "\n" + (page.extract_text() or "")

            for table in page.extract_tables():

                extracted = extract_table_records(table or [])

                if extracted:
                    return extracted

    if text.strip():
        return extract_text_records(text)

    # Scanned PDF fallback using OCR.
    try:
        from pdf2image import convert_from_path

        images = convert_from_path(
            file_path,
            dpi=250
        )

        for image in images:

            text += "\n" + pytesseract.image_to_string(image)

    except Exception as exc:
        raise ValueError(
            "Could not read scanned PDF. Check PDF OCR dependencies: "
            + str(exc)
        )

    return extract_text_records(text)


def extract_image(file_path):

    image = Image.open(file_path)

    # OCR extraction.
    text = pytesseract.image_to_string(
        image,
        config="--psm 6"
    )

    return extract_text_records(text)


def extract_text_records(text):

    """
    Basic labelled-text extraction.

    Example:

    First Name: John
    Last Name: Smith
    Gender: Male
    Class: SS1
    """

    records = []

    current = {}

    aliases = {}

    for field, names in STUDENT_FIELD_ALIASES.items():

        for name in names:
            aliases[normalize_header(name)] = field

    for line in text.splitlines():

        line = line.strip()

        if not line:
            continue

        parts = re.split(r"[:=\t]", line, maxsplit=1)

        if len(parts) == 2:

            key = normalize_header(parts[0])
            value = parts[1].strip()

            field = aliases.get(key)

            if field:

                current[field] = value

                if (
                    field == "last_name"
                    and current.get("first_name")
                ):

                    records.append(
                        clean_student_record(current)
                    )

                    current = {}

    if current.get("first_name"):
        records.append(clean_student_record(current))

    return records


def extract_student_file(upload):

    extension = os.path.splitext(upload.name)[1].lower()

    allowed = [
        ".docx",
        ".xlsx",
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".tif",
        ".tiff",
    ]

    if extension not in allowed:
        raise ValueError("Unsupported file format.")

    with tempfile.NamedTemporaryFile(
        delete=False,
        suffix=extension
    ) as temp:

        for chunk in upload.chunks():
            temp.write(chunk)

        file_path = temp.name

    try:

        if extension == ".docx":
            records = extract_word(file_path)

        elif extension == ".xlsx":
            records = extract_excel(file_path)

        elif extension == ".pdf":
            records = extract_pdf(file_path)

        else:
            records = extract_image(file_path)

        return records

    finally:

        if os.path.exists(file_path):
            os.remove(file_path)

# ==========================================================
# BULK STUDENT UPLOAD AND EXTRACTION API
# ==========================================================

@login_required
@user_passes_test(
    lambda u: is_schooladmin(u) or is_superadmin(u)
)
@require_POST
def bulk_extract_students(request, school_id):

    school = get_object_or_404(School, id=school_id)

    # Verify school ownership.
    if not is_superadmin(request.user):

        admin_school = request.user.school_admin_profile.school

        if admin_school.id != school.id:
            return JsonResponse(
                {"error": "You cannot access this school."},
                status=403
            )

    upload = request.FILES.get("student_file")

    if not upload:
        return JsonResponse(
            {"error": "Please select a document."},
            status=400
        )

    if upload.size > 15 * 1024 * 1024:
        return JsonResponse(
            {"error": "Maximum upload size is 15MB."},
            status=400
        )

    try:

        records = extract_student_file(upload)

        if not records:
            return JsonResponse({
                "error": (
                    "No student records were detected. "
                    "Please upload a properly formatted document."
                )
            }, status=400)

        # Prevent excessively large imports.
        if len(records) > 300:
            return JsonResponse({
                "error": "Maximum 300 students per upload."
            }, status=400)

        
        reserved_admissions = set()
        reserved_usernames = set()

        for record in records:

            credentials = generate_student_credentials(
                school,
                reserved_admissions=reserved_admissions,
                reserved_usernames=reserved_usernames
    )

            record.update(credentials)

            record["school_class"] = record.get(
                "school_class", ""
            )


        return JsonResponse({
            "success": True,
            "count": len(records),
            "students": records,
            "message": (
                f"{len(records)} student records extracted successfully."
            )
        })

    except Exception as exc:

        return JsonResponse({
            "error": str(exc)
        }, status=400)



@login_required
@user_passes_test(is_superadmin)
def super_admin_dashboard(request):
    schools = School.objects.all()

    # Define portal links here
    portal_links = [
        ('Students', 'students'),
        ('Teachers', 'teachers'),
        ('Results', 'results'),
        ('CBT', 'cbt'),
        ('Notes', 'notes'),
        ('Assignments', 'assignments'),
        ('Attendance', 'attendance'),
    ]

    context = {
        'schools': schools,
        'user_role': 'Super Admin',
        'portal_links': portal_links,
    }
    return render(request, 'school_admin/super_admin_dashboard.html', context)


@login_required
@user_passes_test(is_schooladmin)
def school_admin_dashboard(request, school_id):
    # Get the school using the ID from the URL
    school = get_object_or_404(School, id=school_id)

    # Optional: Ensure this admin belongs to this school
    if request.user.school.id != school.id:
        return HttpResponse("Unauthorized", status=403)
    
    # ✅ ADD THIS BLOCK HERE
    from accounts.models import SystemSetting

    system = SystemSetting.objects.first()
    current_session = system.current_session if system else None

    # Aggregate counts for dashboard
    student_count = Student.objects.filter(school=school).count()
    classes = SchoolClass.objects.filter(school=school)
    class_count = classes.count()
    teacher_count = Teacher.objects.filter(school=school).count()
    result_count = Score.objects.filter(school=school).count()
    cbt_count = CBTExam.objects.filter(school=school).count()
    lesson_count = LessonNote.objects.filter(school=school).count()
    assignment_count = Assignment.objects.filter(school=school).count()
    attendance_records = Attendance.objects.filter(school=school,session=current_session)
    attendance_count = attendance_records.count()
    present_count = attendance_records.filter(status='present').count()
    attendance_percent = 0
    if attendance_count > 0:
        attendance_percent = round(
            (present_count / attendance_count) * 100,
            1
        )
    announcement_count = Announcement.objects.filter(school=school).count()
    subject_count = Subject.objects.filter(school=school).count()
    classes = SchoolClass.objects.filter(school=school).prefetch_related('students')
    class_subject_teacher_count = ClassSubjectTeacher.objects.filter(school_class__school=school).count()
    class_score_settings = ClassScoreSetting.objects.filter(school_class__school=school).select_related('school_class')
    

    # Chart data
    class_names = []
    class_student_counts = []

    for c in classes:
        class_names.append(c.name)
        class_student_counts.append(c.students.count())

    subject_names = list(
        Subject.objects.filter(school=school).values_list("name", flat=True)
    )

    context = {
        'school': school,
        'user_role': 'School Admin',
        'student_count': student_count,
        'teacher_count': teacher_count,
        'result_count': result_count,
        'cbt_count': cbt_count,
        'lesson_count': lesson_count,
        'assignment_count': assignment_count,
        'attendance_count': attendance_count,
        'attendance_percent': attendance_percent,
        'announcement_count': announcement_count,
        'subject_count': subject_count,
        "classes": classes,
        'current_session': current_session,
        "class_names": class_names,
        "class_student_counts": class_student_counts,
        "subject_names": subject_names,
        'class_score_settings': class_score_settings,
        "class_count": class_count,
        "class_subject_teacher_count": class_subject_teacher_count
    }

    return render(request, 'school_admin/school_admin_dashboard.html', context)







from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction

from  students.models import Student
from .forms import StudentCreateForm, StudentUpdateForm



# LIST STUDENTS
# LIST STUDENTS
@login_required
@user_passes_test(
    lambda u: is_schooladmin(u) or is_superadmin(u)
)
def student_list(request, school_id):

    # Base queryset
    students = Student.objects.filter(
        school_id=school_id
    ).select_related("user", "school_class").order_by("id")

    # FILTER BY CLASS
    class_id = request.GET.get("class_id")
    if class_id:
        students = students.filter(school_class_id=class_id)

    # Get school
    school = request.user.school_admin_profile.school

    # Get all classes in this school
    classes = SchoolClass.objects.filter(school_id=school_id)

    # PAGINATION: 20 STUDENTS PER PAGE
    paginator = Paginator(students, 20)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "school_admin/super_admin_student_list.html", {
        "students": page_obj,
        "page_obj": page_obj,
        "school": school,
        "classes": classes,
        "selected_class": class_id,
    })

    
from results.utils import generate_unique_username
from django.contrib.auth import get_user_model

User = get_user_model()  # ✅ Use the active user model

#from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from accounts.models import User
from .forms import StudentCreateForm  # 👈 separate forms like you did for accountant

# ==========================================================
# BULK STUDENT REGISTRATION
# ==========================================================


@login_required
@user_passes_test(
    lambda u: is_schooladmin(u) or is_superadmin(u)
)
@require_POST
def bulk_save_students(request, school_id):

    school = get_object_or_404(School, id=school_id)

    if not is_superadmin(request.user):
        admin_school = request.user.school_admin_profile.school

        if admin_school.id != school.id:
            return JsonResponse(
                {"error": "Unauthorized school access."},
                status=403
            )

    try:
        payload = json.loads(request.body)
        students_data = payload.get("students", [])

        parent_sms_opt_in = (
            payload.get("parent_sms_opt_in") is True
        )

    except (json.JSONDecodeError, AttributeError, TypeError):
        return JsonResponse({
            "error": "Invalid student data."
        }, status=400)

    if not isinstance(students_data, list) or not students_data:
        return JsonResponse({
            "error": "No students submitted."
        }, status=400)

    if len(students_data) > 300:
        return JsonResponse({
            "error": "Maximum 300 students per submission."
        }, status=400)

    successful = []
    failed = []

    # --------------------------------------------------
    # LOAD SCHOOL CLASSES ONCE
    # --------------------------------------------------

    school_classes = {
        item.name.strip().casefold(): item
        for item in SchoolClass.objects.filter(
            school=school
        ).only("id", "name")
    }

    # --------------------------------------------------
    # CHECK EXISTING CREDENTIALS IN BATCHES
    # --------------------------------------------------

    admission_numbers = {
        str(data.get("admission_no", "")).strip()
        for data in students_data
        if isinstance(data, dict) and data.get("admission_no")
    }

    usernames = {
        str(data.get("username", "")).strip()
        for data in students_data
        if isinstance(data, dict) and data.get("username")
    }

    existing_admissions = set(
        Student.objects.filter(
            admission_no__in=admission_numbers
        ).values_list("admission_no", flat=True)
    )

    UserModel = get_user_model()

    existing_usernames = set(
        UserModel.objects.filter(
            username__in=usernames
        ).values_list("username", flat=True)
    )

    # Prevent duplicate credentials within this upload.
    processed_admissions = set()
    processed_usernames = set()

    # --------------------------------------------------
    # REGISTER STUDENTS
    # --------------------------------------------------

    for index, data in enumerate(students_data, start=1):

        if not isinstance(data, dict):
            failed.append({
                "row": index,
                "name": "",
                "error": "Invalid student record.",
                "data": {}
            })
            continue

        try:

            with transaction.atomic():

                class_name = str(
                    data.get("school_class") or ""
                ).strip()

                school_class = None

                if class_name:

                    school_class = school_classes.get(
                        class_name.casefold()
                    )

                    if not school_class:
                        raise ValueError(
                            f"Class '{class_name}' does not exist "
                            "in this school."
                        )

                admission_no = str(
                    data.get("admission_no") or ""
                ).strip()

                username = str(
                    data.get("username") or ""
                ).strip()

                password = str(
                    data.get("password") or ""
                )

                if not re.fullmatch(r"\d{5}", password):
                    raise ValueError(
                        "Password must contain exactly five digits."
                    )

                if not admission_no or not username:
                    raise ValueError(
                        "Admission number and username are required."
                    )

                if (
                    admission_no in existing_admissions
                    or admission_no in processed_admissions
                ):
                    raise ValueError(
                        f"Admission number {admission_no} already exists "
                        "or is duplicated in this upload."
                    )

                if (
                    username in existing_usernames
                    or username in processed_usernames
                ):
                    raise ValueError(
                        f"Username {username} already exists "
                        "or is duplicated in this upload."
                    )

                # Prepare data for the existing registration form.
                form_data = {
                    "first_name": str(
                        data.get("first_name") or ""
                    ).strip(),

                    "last_name": str(
                        data.get("last_name") or ""
                    ).strip(),

                    "username": username,

                    "email": str(
                        data.get("email") or ""
                    ).strip(),

                    "password": password,

                    "admission_no": admission_no,

                    "school_class": (
                        school_class.pk if school_class else ""
                    ),

                    "dob": data.get("dob") or "",

                    "gender": data.get("gender") or "",

                    "parent_name": data.get("parent_name") or "",

                    "parent_email": data.get("parent_email") or "",

                    "parent_phone": data.get("parent_phone") or "",

                    "parent_whatsapp_opt_in": False,

                    "parent_sms_opt_in": parent_sms_opt_in,

                    "student_email": data.get("student_email") or "",
                }

                form = StudentCreateForm(
                    data=form_data,
                    school=school
                )

                if not form.is_valid():

                    errors = "; ".join(
                        f"{field}: {', '.join(messages_list)}"
                        for field, messages_list in form.errors.items()
                    )

                    raise ValueError(errors)

                student = form.save()

                # Reserve credentials after successful registration.
                existing_admissions.add(admission_no)
                existing_usernames.add(username)

                processed_admissions.add(admission_no)
                processed_usernames.add(username)

                successful.append({
                    "name": student.full_name(),
                    "admission_no": student.admission_no,
                    "username": username,
                    "password": password,

                    # Include the actual registered class in the response.
                    "school_class": (
                        school_class.name if school_class else ""
                    ),
                })

        except Exception as exc:

            import traceback

            print(
                "\n========== BULK STUDENT REGISTRATION ERROR =========="
            )
            traceback.print_exc()
            print("=====================================================")

            failed.append({
                "row": index,

                "name": (
                    f"{data.get('first_name', '')} "
                    f"{data.get('last_name', '')}"
                ).strip(),

                "error": str(exc),
                "data": data
            })

    return JsonResponse({
        "success": len(successful) > 0,
        "created": len(successful),
        "failed": len(failed),
        "successful_students": successful,
        "failed_students": failed,

        "message": (
            f"{len(successful)} students registered successfully. "
            f"{len(failed)} records failed."
        )
    })


@login_required
@user_passes_test(lambda u: is_schooladmin(u) or is_superadmin(u))
@transaction.atomic
def student_create(request, school_id):
    school = get_object_or_404(School, id=school_id)

    if request.method == "POST":
        form = StudentCreateForm(request.POST, request.FILES, school=school)
        if form.is_valid():
            student = form.save()  # ✅ User is created automatically
            messages.success(
                request,
                f"Student '{student.user.get_full_name()}' created successfully"
            )
            return redirect("school_admin:admin_student_list", school_id=school.id)
        else:
            # Generic error message (field errors still show inline in template)
            messages.error(request, "Error creating student. Please fix the errors below.")

    else:
        form = StudentCreateForm(school=school)

    return render(
        request,
        "school_admin/admin_student_form.html",
        {
            "form": form,
            "school": school,
        }
    )



# ==========================================================
# DOWNLOAD BULK STUDENT EXCEL TEMPLATE
# ==========================================================

@login_required
@user_passes_test(
    lambda u: is_schooladmin(u) or is_superadmin(u)
)
def download_student_excel_template(request, school_id):

    school = get_object_or_404(School, id=school_id)

    # Verify school ownership
    if not is_superadmin(request.user):

        admin_school = request.user.school_admin_profile.school

        if admin_school.id != school.id:
            messages.error(
                request,
                "You cannot download a template for this school."
            )

            return redirect(
                "school_admin:admin_student_create",
                school_id=school_id
            )

    workbook = Workbook()

    # ======================================================
    # SHEET 1: STUDENTS
    # ======================================================

    sheet = workbook.active
    sheet.title = "Students"

    headers = [
        "First Name",
        "Last Name",
        "Account Email",
        "Student Email",
        "Class",
        "Gender",
        "Date of Birth",
        "Parent Name",
        "Parent Email",
        "Parent Phone",
    ]

    sheet.append(headers)

    # Header formatting
    for cell in sheet[1]:

        cell.font = Font(
            bold=True,
            color="FFFFFF",
            size=11
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="2563EB"
        )

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )

    sheet.row_dimensions[1].height = 30

    # Column widths
    widths = [
        20, 20, 30, 30, 20,
        15, 18, 25, 30, 20
    ]

    for index, width in enumerate(widths, start=1):

        sheet.column_dimensions[
            get_column_letter(index)
        ].width = width

    # Freeze header
    sheet.freeze_panes = "A2"

    # Enable filters
    sheet.auto_filter.ref = "A1:J301"

    # Gender dropdown
    gender_validation = DataValidation(
        type="list",
        formula1='"Male,Female"',
        allow_blank=True
    )

    sheet.add_data_validation(gender_validation)

    gender_validation.add("F2:F301")

    # Date format
    for row in range(2, 302):
        sheet[f"G{row}"].number_format = "yyyy-mm-dd"

    # ======================================================
    # SHEET 2: INSTRUCTIONS
    # ======================================================

    instructions = workbook.create_sheet("Instructions")

    instruction_rows = [

        ["BULK STUDENT REGISTRATION TEMPLATE"],

        ["School", school.name],

        ["IMPORTANT INSTRUCTIONS"],

        ["1", "Enter one student's information per row."],

        ["2", "First Name and Last Name are compulsory."],

        ["3", "Account Email is optional."],

        ["4", "Student Email is optional and separate from Account Email."],

        ["5", "Enter the exact class name as registered in the school portal."],

        ["6", "Gender must be Male or Female."],

        ["7", "Use YYYY-MM-DD for Date of Birth."],

        ["8", "Leave unavailable information blank."],

        ["9", "Do not add admission numbers, usernames or passwords."],

        ["10", "The school portal generates admission numbers, usernames and temporary passwords automatically."],

        ["11", "Upload the completed workbook using Bulk Student Registration."],

        ["12", "Review all extracted records before saving."],

    ]

    for row in instruction_rows:
        instructions.append(row)

    instructions.merge_cells("A1:B1")

    instructions["A1"].font = Font(
        bold=True,
        size=15,
        color="FFFFFF"
    )

    instructions["A1"].fill = PatternFill(
        fill_type="solid",
        fgColor="2563EB"
    )

    instructions["A1"].alignment = Alignment(
        horizontal="center"
    )

    instructions.column_dimensions["A"].width = 18
    instructions.column_dimensions["B"].width = 95

    for row in range(2, instructions.max_row + 1):

        instructions.cell(row, 2).alignment = Alignment(
            wrap_text=True,
            vertical="top"
        )

    instructions.freeze_panes = "A4"

    # ======================================================
    # DOWNLOAD RESPONSE
    # ======================================================

    response = HttpResponse(
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )

    filename = f"{school.name}_Student_Registration_Template.xlsx"

    response["Content-Disposition"] = (
        f'attachment; filename="{filename}"'
    )

    workbook.save(response)

    return response

    

# ------------------- EDIT STUDENT -------------------
@login_required
@user_passes_test(lambda u: is_schooladmin(u) or is_superadmin(u))
def student_edit(request, school_id, student_id):
    # Get the school from the logged-in admin profile
    school = request.user.school_admin_profile.school
    student = get_object_or_404(Student, id=student_id, school=school)

    if request.method == "POST":
        form = StudentUpdateForm(request.POST, request.FILES, instance=student, school=school)
        if form.is_valid():
            form.save()
            messages.success(request, f"Student '{student.user.get_full_name()}' updated successfully.")
            return redirect("school_admin:admin_student_list", school_id=school.id)
    else:
        form = StudentUpdateForm(instance=student, school=school)

    return render(request, "school_admin/admin_student_form.html", {
        "form": form,
        "student": student,
        "school": school
    })

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import get_object_or_404, redirect, render
from django.db import transaction


@login_required
@user_passes_test(
    lambda u: is_schooladmin(u) or is_superadmin(u)
)
def student_delete(request, school_id, student_id):
    school = request.user.school_admin_profile.school

    student = get_object_or_404(
        Student,
        id=student_id,
        school=school
    )

    if request.method == "POST":
        student_username = student.user.username

        with transaction.atomic():
            # Deleting the user automatically deletes the Student profile.
            student.user.delete()

        messages.success(
            request,
            f"Student account '{student_username}' was deleted successfully."
        )

        return redirect(
            "school_admin:admin_student_list",
            school_id=school.id
        )

    return render(
        request,
        "school_admin/admin_student_confirm_delete.html",
        {
            "student": student,
            "school": school
        }
    )
# views.py

@login_required
@user_passes_test(lambda u: is_schooladmin(u) or is_superadmin(u))
def toggle_user_status(request, school_id, user_id):

    # =========================================================
    # GET SCHOOL
    # =========================================================

    if is_superadmin(request.user):
        school = get_object_or_404(
            School,
            id=school_id
        )
    else:
        school = request.user.school_admin_profile.school

        if school.id != int(school_id):
            messages.error(
                request,
                "You are not allowed to modify users from this school."
            )

            return redirect(
                request.META.get("HTTP_REFERER", "/")
            )

    # =========================================================
    # GET THE CORRECT CUSTOM USER MODEL
    # =========================================================

    UserModel = get_user_model()

    user = get_object_or_404(
        UserModel,
        id=user_id
    )

    # =========================================================
    # VERIFY THAT THIS USER BELONGS TO THE SELECTED SCHOOL
    # =========================================================

    if user.school_id != school.id:
        messages.error(
            request,
            "This user does not belong to the selected school."
        )

        return redirect(
            request.META.get("HTTP_REFERER", "/")
        )

    # =========================================================
    # PREVENT SELF-DEACTIVATION
    # =========================================================

    if user.id == request.user.id:
        messages.error(
            request,
            "You cannot deactivate your own account."
        )

        return redirect(
            request.META.get("HTTP_REFERER", "/")
        )

    # =========================================================
    # TOGGLE LOGIN STATUS
    # =========================================================

    user.is_active = not user.is_active

    user.save(
        update_fields=["is_active"]
    )

    status = (
        "activated"
        if user.is_active
        else "deactivated"
    )

    name = (
        user.get_full_name()
        or user.username
    )

    messages.success(
        request,
        f"{name} has been {status} successfully."
    )

    return redirect(
        request.META.get("HTTP_REFERER", "/")
    )

    
@login_required
@user_passes_test(lambda u: is_schooladmin(u) or is_superadmin(u))
def change_student_class(request, school_id, student_id):
    school = request.user.school_admin_profile.school

    student = get_object_or_404(
        Student,
        id=student_id,
        school=school
    )

    if request.method == "POST":
        new_class_id = request.POST.get("new_class")

        new_class = get_object_or_404(
            SchoolClass,
            id=new_class_id,
            school=school
        )

        old_class = student.school_class

        if old_class != new_class:
            student.school_class = new_class
            student.save()

            messages.success(
                request,
                f"{student.full_name()} moved from "
                f"{old_class} to {new_class} successfully."
            )

        return redirect(
            "school_admin:admin_student_list",
            school_id=school.id
        )

    classes = SchoolClass.objects.filter(school=school)

    return render(
        request,
        "school_admin/change_student_class.html",
        {
            "student": student,
            "classes": classes,
            "school": school,
        }
    )    

#CBT


from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.db import transaction
from django.utils import timezone

from cbt.models import CBTExam, CBTQuestion, CBTSubmission, Subject
from .forms import CBTExamForm, CBTQuestionForm
from accounts.decorators import school_admin_or_superadmin_required, get_user_school

# Dashboard: list exams for a school (school_id passed)
@portal_required("cbt")
@school_admin_or_superadmin_required
def admin_dashboard(request, school_id=None):
    user_school = get_user_school(request)
    if getattr(request.user, "is_superadmin", False):
        # superadmin can pass school_id or see all exams
        if school_id:
            exams = CBTExam.objects.filter(school_id=school_id).order_by('-start_time')
            school = get_object_or_404(School, id=school_id)
        else:
            exams = CBTExam.objects.all().order_by('-start_time')
            school = None
    else:
        # school admin
        school = user_school
        exams = CBTExam.objects.filter(school=school).order_by('-start_time')

    context = {'exams': exams, 'school': school}
    return render(request, 'school_admin/admin_question_dashboard.html', context)


# Create exam
@portal_required("cbt")
@school_admin_or_superadmin_required
def exam_create(request, school_id):
    school = get_object_or_404(School, id=school_id)
    if not getattr(request.user, "is_superadmin", False) and request.user.school_admin_profile.school_id != school.id:
        raise PermissionDenied

    if request.method == 'POST':
        form = CBTExamForm(request.POST, user=request.user)
        if form.is_valid():
            exam = form.save(commit=False)
            exam.school = school
            # optionally assign created_by if teacher
            exam.created_by = getattr(request.user, 'teacher_profile', None)
            exam.save()
            messages.success(request, "Exam created.")
            return redirect('school_admin:admin_dashboard', school_id=school.id)
    else:
        form = CBTExamForm(user=request.user)
    return render (request, 'school_admin/exam_create.html', {'form': form, 'school': school})


# Edit exam
@school_admin_or_superadmin_required
def exam_edit(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)
    if request.method == 'POST':
        form = CBTExamForm(request.POST, instance=exam, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Exam updated.")
            return redirect('school_admin:admin_dashboard', school_id=school.id)
    else:
        form = CBTExamForm(instance=exam, user=request.user)
    return render(request, 'school_admin/exam_create.html', {'form': form, 'exam': exam, 'school': school})



# Delete exam
@school_admin_or_superadmin_required
def exam_delete(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)
    if request.method == 'POST':
        exam.delete()
        messages.success(request, "Exam deleted.")
        return redirect('school_admin:admin_dashboard', school_id=school.id)
    return render(request, 'school_admin/exam_delete.html', {'exam': exam, 'school': school})


# Manage Questions list + add question
@school_admin_or_superadmin_required
def manage_questions(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)
    questions = exam.questions.all().order_by('id')
    return render(request, 'cbt/admin/questions_list.html', {'exam': exam, 'questions': questions, 'school': school})


@school_admin_or_superadmin_required
def question_create(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)
    if request.method == 'POST':
        form = CBTQuestionForm(request.POST)
        if form.is_valid():
            q = form.save(commit=False)
            q.exam = exam
            q.save()
            messages.success(request, "Question added.")
            return redirect('cbt:manage_questions', school_id=school.id, exam_id=exam.id)
    else:
        form = CBTQuestionForm()
    return render(request, 'cbt/admin/question_form.html', {'form': form, 'exam': exam, 'school': school})


@school_admin_or_superadmin_required
def question_edit(request, school_id, exam_id, question_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)
    q = get_object_or_404(CBTQuestion, id=question_id, exam=exam)
    if request.method == 'POST':
        form = CBTQuestionForm(request.POST, instance=q)
        if form.is_valid():
            form.save()
            messages.success(request, "Question updated.")
            return redirect('school_admin:manage_questions', school_id=school.id, exam_id=exam.id)
    else:
        form = CBTQuestionForm(instance=q)
    return render(request, 'school_admin/exam_create.html', {'form': form, 'exam': exam, 'question': q, 'school': school})


@school_admin_or_superadmin_required
def question_delete(request, school_id, exam_id, question_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)
    q = get_object_or_404(CBTQuestion, id=question_id, exam=exam)
    if request.method == 'POST':
        q.delete()
        messages.success(request, "Question deleted.")
        return redirect('school_admin:manage_questions', school_id=school.id, exam_id=exam.id)
    return render(request, 'school_admin/exam_delete.html', {'question': q, 'exam': exam, 'school': school})


# Toggle publish
@school_admin_or_superadmin_required
def exam_toggle_active(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)
    exam.active = not exam.active
    exam.save()
    messages.success(request, f"Exam {'published' if exam.active else 'unpublished'}.")
    return redirect('cbt:admin_dashboard', school_id=school.id)



from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.urls import reverse
from cbt.models import CBTExam, CBTQuestion, CBTSubmission
from django.contrib import messages
import math

@login_required
def start_exam(request, exam_id):
    exam = get_object_or_404(CBTExam, id=exam_id)
    # check eligible (student's class, active)
    student = getattr(request.user, 'student_profile', None)
    if not student:
        messages.error(request, "Only students can take exams.")
        return redirect('accounts:portal_selection')

    if exam.school_id != student.school_id:
        messages.error(request, "You are not allowed to take this exam.")
        return redirect('accounts:portal_selection')

    if not exam.is_active():
        messages.error(request, "This exam is not active.")
        return redirect('students:student_dashboard')

    # create or resume submission
    submission, created = CBTSubmission.objects.get_or_create(student=student, exam=exam, defaults={
        'started_on': timezone.now(),
        'total_questions': exam.questions.count()
    })

    # calculate page = 1
    return redirect('cbt:exam_page', exam_id=exam.id, page=1)


@login_required
def exam_question_page(request, exam_id, page):
    exam = get_object_or_404(CBTExam, id=exam_id)
    student = getattr(request.user, 'student_profile', None)
    if not student or exam.school_id != student.school_id:
        messages.error(request, "You can't take this exam.")
        return redirect('accounts:portal_selection')

    # get questions and pagination
    questions = list(exam.questions.all())
    total = len(questions)
    if total == 0:
        messages.error(request, "No questions for this exam.")
        return redirect('students:student_dashboard')

    page = int(page)
    if page < 1 or page > total:
        return redirect('cbt:exam_page', exam_id=exam.id, page=1)

    q = questions[page-1]
    shuffled_options = q.get_shuffled_options()



    # handle saving answer if POST
    if request.method == 'POST':
        selected = request.POST.get('answer')  # e.g., 'A'
        submission = CBTSubmission.objects.get(student=student, exam=exam)
        raw = submission.raw_answers or {}
        raw[str(q.id)] = selected or ''
        submission.raw_answers = raw
        submission.save()
        # navigate to next or submit
        if request.POST.get('action') == 'next':
            if page < total:
                return redirect('cbt:exam_page', exam_id=exam.id, page=page+1)
        elif request.POST.get('action') == 'prev':
            if page > 1:
                return redirect('cbt:exam_page', exam_id=exam.id, page=page-1)
        elif request.POST.get('action') == 'submit':
            return redirect('cbt:submit_exam', exam_id=exam.id)

    # Remaining time calculation: use started_on + duration
    submission = CBTSubmission.objects.get(student=student, exam=exam)
    elapsed = (timezone.now() - submission.started_on).total_seconds()
    remaining = max(0, exam.duration_minutes*60 - elapsed)

    context = {
        'exam': exam,
        'question': q,
        'page': page,
        'total': total,
        'shuffled_options': shuffled_options,  # dict new_label -> text
        'remaining_seconds': int(remaining),
        'submission': submission,
    }
    return render(request, 'cbt/student/question_page.html', context)


@login_required
def submit_exam(request, exam_id):
    exam = get_object_or_404(CBTExam, id=exam_id)
    student = getattr(request.user, 'student_profile', None)
    if not student:
        messages.error(request, "Only students may submit exams.")
        return redirect('accounts:portal_selection')

    submission = get_object_or_404(CBTSubmission, exam=exam, student=student)

    # compute results
    questions = list(exam.questions.all())
    raw = submission.raw_answers or {}
    total_q = len(questions)
    correct = 0
    wrong = 0
    for q in questions:
        ans = raw.get(str(q.id), '')
        if ans == q.correct_option:
            correct += 1
        elif ans == '':
            # attempted? treat empty as wrong or not attempted per your policy
            pass
        else:
            wrong += 1

    submission.completed_on = timezone.now()
    submission.total_questions = total_q
    submission.correct_answers = correct
    submission.wrong_answers = wrong
    submission.score = sum([q.marks for q in questions if raw.get(str(q.id), '') == q.correct_option])
    submission.percentage = (submission.score / (sum(q.marks for q in questions) or 1)) * 100
    submission.status = 'Passed' if submission.percentage >= 50 else 'Failed'
    submission.save()

    messages.success(request, "Exam submitted. See result.")
    return redirect('cbt:view_result', exam_id=exam.id)


@login_required
def view_result(request, exam_id):
    exam = get_object_or_404(CBTExam, id=exam_id)
    student = getattr(request.user, 'student_profile', None)
    if not student:
        messages.error(request, "Only students may view results here.")
        return redirect('accounts:portal_selection')

    submission = get_object_or_404(CBTSubmission, exam=exam, student=student)
    questions = exam.questions.all()
    # build detailed view
    details = []
    for q in questions:
        ans = submission.raw_answers.get(str(q.id), '') if submission.raw_answers else ''
        details.append({
            'question': q,
            'selected': ans,
            'correct': q.correct_option,
            'is_correct': ans == q.correct_option
        })

    return render(request, 'cbt/student/result.html', {
        'exam': exam,
        'submission': submission,
        'details': details
    })



from django.db.models import Avg  # Add this at the top of your views.py

@school_admin_or_superadmin_required
def submissions_list(request, school_id, exam_id):
    school = get_object_or_404(
        School,
        id=school_id
    )

    exam = get_object_or_404(
        CBTExam,
        id=exam_id,
        school=school
    )

    submissions = (
        CBTSubmission.objects
        .filter(exam=exam)
        .select_related(
            "student__user",
            "student__school",
            "admission_candidate"
        )
        .order_by("-completed_on")
    )

    # ============================================
    # PREPARE DISPLAY DATA
    # FOR BOTH NORMAL STUDENTS AND ADMISSION CANDIDATES
    # ============================================

    for submission in submissions:

        if submission.admission_candidate:

            submission.display_name = (
                submission.admission_candidate.student_name
            )

            submission.display_class = (
                submission.admission_candidate.class_applying_for
            )

            submission.display_type = "Admission Candidate"

        elif submission.student:

            submission.display_name = (
                submission.student.full_name
            )

            submission.display_class = (
                submission.student.school_class
            )

            submission.display_type = "Student"

        else:

            submission.display_name = "Unknown Candidate"
            submission.display_class = "-"
            submission.display_type = "Unknown"


    # ============================================
    # SUMMARY
    # ============================================

    total_attempts = submissions.count()

    avg_percentage = (
        submissions.aggregate(
            Avg("percentage")
        )["percentage__avg"]
        or 0
    )

    pass_count = submissions.filter(
        status="Pass"
    ).count()

    fail_count = submissions.filter(
        status="Fail"
    ).count()


    context = {
        "school": school,
        "exam": exam,
        "exam_id": exam_id,
        "submissions": submissions,

        "total_attempts": total_attempts,

        "avg_percentage": round(
            avg_percentage,
            2
        ),

        "pass_count": pass_count,
        "fail_count": fail_count,
    }


    return render(
        request,
        "school_admin/admin_exam_submission_list.html",
        context
    )





# cbt/views.py
from django.forms import modelformset_factory
from django.shortcuts import render, redirect, get_object_or_404
from cbt.models import CBTExam, CBTQuestion, QuestionBank
from .forms import CBTQuestionForm, QuestionBankForm
from django.contrib.auth.decorators import login_required, user_passes_test

def is_admin(user):
    return user.is_superadmin or hasattr(user, 'school')

@login_required
@user_passes_test(is_admin)
def bulk_question_admin(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)

    if not (request.user.is_superadmin or request.user.school == school):
        raise PermissionDenied("You are not allowed to manage this school's exams.")

    CBTQuestionFormSet = modelformset_factory(
        CBTQuestion,
        form=CBTQuestionForm,
        extra=50,
        max_num=50,
        can_delete=True
    )

    if request.method == "POST":
        formset = CBTQuestionFormSet(
            request.POST,
            queryset=CBTQuestion.objects.none()
        )

        if formset.is_valid():

            # Handle deleted forms (IMPORTANT: modelformset uses deleted_forms)
            for form in formset.deleted_forms:
                if form.instance.pk:  # Only delete existing DB records
                    form.instance.delete()

            # Save all new valid (non-empty) questions
            questions = formset.save(commit=False)

            for q in questions:
                # Skip fully empty forms
                if not q.text:
                    continue

                q.exam = exam
                q.save()

            messages.success(request, "Questions added successfully!")
            return redirect(
                "school_admin:preview_questions",
                school_id=school.id,
                exam_id=exam.id
            )

    else:
        formset = CBTQuestionFormSet(queryset=CBTQuestion.objects.none())

    return render(
        request,
        "school_admin/admin_bulk_questions.html",
        {"school": school, "exam": exam, "formset": formset}
    )





def preview_questions(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)

    questions = CBTQuestion.objects.filter(exam=exam)

    return render(request, "school_admin/admin_preview_questions.html", {
        "school": school,
        "exam": exam,
        "questions": questions,
    })




from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from cbt.models import CBTExam, CBTQuestion

@login_required
def exam_preview(request, school_id, exam_id):
    """
    Allows the school admin to preview an exam exactly as students will see it,
    but without shuffling and without answer submission.
    """
    # Confirm exam belongs to this school
    exam = get_object_or_404(CBTExam, id=exam_id, school_id=school_id)

    # Load questions in defined order
    questions = CBTQuestion.objects.filter(exam=exam).order_by("id")

    context = {
        "school_id": school_id,
        "exam": exam,
        "questions": questions,
    }
    return render(request, "school_admin/exam_preview.html", context)


from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from cbt.models import CBTExam, CBTQuestion, Topic

@login_required
def question_list(request, school_id, exam_id):
    """
    List all questions for an exam for school admins.
    """
    exam = get_object_or_404(CBTExam, id=exam_id, school_id=school_id)
    questions = CBTQuestion.objects.filter(exam=exam).order_by("id")

    context = {
        "school_id": school_id,
        "exam": exam,
        "questions": questions,
    }
    return render(request, "school_admin/question_list.html", context)


@login_required
def activate_exam(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)

    # permission: super admin OR school admin owning this school
    if not (request.user.is_superadmin or request.user.school_id == school_id):
        raise PermissionDenied()

    exam = get_object_or_404(CBTExam, id=exam_id, school=school)

    exam.active = True
    exam.save()

    messages.success(request, f"{exam.title} has been activated.")
    return redirect("school_admin:admin_dashboard", school_id=school.id)

@login_required
def deactivate_exam(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)

    if not (request.user.is_superadmin or request.user.school_id == school_id):
        raise PermissionDenied()

    exam = get_object_or_404(CBTExam, id=exam_id, school=school)

    exam.active = False
    exam.save()

    messages.info(request, f"{exam.title} has been deactivated.")
    return redirect("school_admin:admin_dashboard", school_id=school.id)

@login_required
def delete_exam(request, school_id, exam_id):
    school = get_object_or_404(School, id=school_id)

    if not (request.user.is_superadmin or request.user.school_id == school_id):
        raise PermissionDenied()

    exam = get_object_or_404(CBTExam, id=exam_id, school=school)

    if request.method == "POST":
        exam.delete()
        messages.success(request, "Exam deleted successfully.")
        return redirect("school_admin:admin_dashboard", school_id=school.id)

    return render(request, "cbt/admin/exam_confirm_delete.html", {"school": school, "exam": exam})



@login_required
def submission_detail(request, school_id, exam_id, submission_id):
    # ✅ Get school, exam, and submission
    school = get_object_or_404(School, id=school_id)
    exam = get_object_or_404(CBTExam, id=exam_id, school=school)
    submission = get_object_or_404(
        CBTSubmission.objects.select_related("student", "exam"),
        id=submission_id,
        exam=exam
    )

    # ✅ Permission check
    if not (request.user.is_superadmin or getattr(request.user, "school", None) == school):
        raise PermissionDenied

    answers = submission.raw_answers or {}

    # 🔹 Preserve answered order
    answered_ids = [int(k) for k in answers.keys() if str(k).isdigit()]
    questions = list(exam.questions.filter(id__in=answered_ids))
    questions.sort(key=lambda q: answered_ids.index(q.id))

    # 🔹 Append unanswered questions
    unanswered = exam.questions.exclude(id__in=answered_ids)
    questions.extend(unanswered)

    # 🔹 Build question map with options and correct answers
    question_map = []
    for q in questions:
        qid = str(q.id)
        selected = answers.get(qid)
        shuffled_opts = answers.get(f"_shuffle_opts_{qid}")

        # Determine correct answer after shuffle
        if shuffled_opts:
            options = []
            correct_letter = None
            for idx, (label, opt) in enumerate(zip(["A", "B", "C", "D"], shuffled_opts)):
                options.append({
                    "label": label,
                    "text": opt.get("text"),
                    "equation": opt.get("equation"),
                    "diagram": opt.get("diagram"),
                })
                # Compare lowercase stripped text to find correct option
                orig_text = getattr(q, f"option_{q.correct_option.lower()}", "").strip().lower()
                if opt.get("text", "").strip().lower() == orig_text:
                    correct_letter = label
        else:
            options = []
            for label in ["A", "B", "C", "D"]:
                options.append({
                    "label": label,
                    "text": getattr(q, f"option_{label.lower()}"),
                    "equation": getattr(q, f"option_{label.lower()}_equation"),
                    "diagram": getattr(q, f"option_{label.lower()}_diagram").url if getattr(q, f"option_{label.lower()}_diagram") else None,
                })
            correct_letter = q.correct_option

        question_map.append({
            "question": q,
            "selected": selected,
            "correct": correct_letter,
            "options": options,
            "marks": getattr(q, "marks", 1),
        })

    return render(request, "school_admin/submission_detail.html", {
        "school": school,
        "exam": exam,
        "submission": submission,
        "question_map": question_map,
    })



from django.core.exceptions import PermissionDenied

# -------------------------
# Permission check
# -------------------------



# -------------------------
# Question Bank List
# -------------------------
from django.core.paginator import Paginator


@login_required
@user_passes_test(is_admin)
def question_bank_list(request):
    user = request.user
    
    school = None
    subjects = []
    classes = []
    topics = []
    questions = QuestionBank.objects.none()


    # Determine accessible questions
    if hasattr(user, "school_admin_profile"):
        school = user.school_admin_profile.school
        questions = QuestionBank.objects.filter(school=school).order_by('-created_at')
        subjects = Subject.objects.filter(school=school)
        classes = SchoolClass.objects.filter(school=school)
        topics = Topic.objects.filter(school=school)
        
    elif hasattr(user, "teacher_profile"):
        teacher = user.teacher_profile
        questions = QuestionBank.objects.filter(created_by=teacher).order_by('-created_at')
        subjects = [s.subject for s in ClassSubjectTeacher.objects.filter(teacher=teacher)]
        classes = SchoolClass.objects.filter(school=teacher.school)
        topics = Topic.objects.filter(school=teacher.school)
    else:
        raise PermissionDenied("You do not have permission to view questions.")

    # Filters
    subject_id = request.GET.get("subject")
    if subject_id:
        questions = questions.filter(subject_id=subject_id)

    topic_id = request.GET.get("topic")
    if topic_id:
        questions = questions.filter(topic_id=topic_id)

    class_id = request.GET.get("class")
    if class_id:
        questions = questions.filter(school_class_id=class_id)



    # Pagination
    paginator = Paginator(questions, 10)  # 10 per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, "school_admin/question_bank/list.html", {
        "questions": page_obj,
        "topics": topics,
        "subjects": subjects,
        "classes": classes,
        "page_obj": page_obj,
        "school": school,
    })



# -------------------------
# Create Question in Bank
# -------------------------
from django.forms import modelformset_factory
from django.contrib import messages
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from .forms import QuestionFormSet, BaseQuestionFormSet


def is_admin(user):
    return user.is_superadmin or hasattr(user, 'school_admin_profile') or hasattr(user, 'teacher_profile')


@login_required
@user_passes_test(is_admin)
def question_bank_create(request):
    user = request.user

    # ---------- USER CONTEXT ----------
    if hasattr(user, "school_admin_profile"):
        school = user.school_admin_profile.school
        subjects = Subject.objects.filter(school=school)
        classes = SchoolClass.objects.filter(school=school)

    elif hasattr(user, "teacher_profile"):
        teacher = user.teacher_profile
        school = teacher.school
        subjects = teacher.subjects.all()
        classes = teacher.classes.all()

    else:
        raise PermissionDenied("You do not have permission.")

    terms = ['1', '2', '3']
    sessions = SESSION_LIST
    topic = ""

    # ---------- FORMSET ----------
    QuestionFormSet = modelformset_factory(
        QuestionBank,
        form=QuestionBankForm,
        formset=BaseQuestionFormSet,
        extra=10,
        max_num=500,
        can_delete=True,
    )

    if request.method == "POST":
        formset = QuestionFormSet(
            request.POST,
            request.FILES,  
            queryset=QuestionBank.objects.none(),
            user=request.user
        )



        selected_subject = request.POST.get("subject", "").strip()
        selected_class = request.POST.get("school_class")
        selected_term = request.POST.get("term")
        selected_session = request.POST.get("session")
        topic_name = request.POST.get("topic", "").strip()

    # ---------- GLOBAL VALIDATION ----------
        if not selected_subject:
            messages.error(request, "Please select a subject before saving.")
            return render(request, "school_admin/question_bank/form.html", {
                "formset": formset,
                "subjects": subjects,
                "classes": classes,
                "terms": terms,
                "sessions": sessions,
                "topic": topic_name,
            })

        if not topic_name:
            messages.error(request, "Please enter a topic for these questions.")
            return render(request, "school_admin/question_bank/form.html", {
                "formset": formset,
                "subjects": subjects,
                "classes": classes,
                "terms": terms,
                "sessions": sessions,
                "topic": topic_name,
            })

    # SAFE CAST (validation already passed)
        selected_subject_id = int(selected_subject)

        topic_instance, _ = Topic.objects.get_or_create(
            name=topic_name,
            school=school,
            subject_id=selected_subject_id
        )

    # ---------- FORMSET VALIDATION ----------
        if not formset.is_valid():
            messages.error(request, "Please correct the errors in the questions below.")
            return render(request, "school_admin/question_bank/form.html", {
                "formset": formset,
                "subjects": subjects,
                "classes": classes,
                "terms": terms,
                "sessions": sessions,
                "topic": topic_name,
                "option_letters": ['a', 'b', 'c', 'd'],
            })

            

    # ---------- STRICT COMPLETENESS CHECK ----------
        incomplete_forms = []

        for i, form in enumerate(formset.forms, start=1):
            if form.cleaned_data.get("DELETE"):
                continue

            data = form.cleaned_data

            has_any_value = any([
                data.get("text"),
                data.get("equation"),
                data.get("diagram"),

                data.get("option_a"),
                data.get("option_a_equation"),
                data.get("option_a_diagram"),

                data.get("option_b"),
                data.get("option_b_equation"),
                data.get("option_b_diagram"),

                data.get("option_c"),
                data.get("option_c_equation"),
                data.get("option_c_diagram"),

                data.get("option_d"),
                data.get("option_d_equation"),
                data.get("option_d_diagram"),
            ])

            def option_is_empty(prefix):
                return not any([
                    data.get(f"{prefix}"),
                    data.get(f"{prefix}_equation"),
                    data.get(f"{prefix}_diagram"),
                ])

            question_empty = not any([
                data.get("text"),
                data.get("equation"),
                data.get("diagram"),
            ])

            required_missing = any([
                question_empty,
                option_is_empty("option_a"),
                option_is_empty("option_b"),
                option_is_empty("option_c"),
                option_is_empty("option_d"),
                not data.get("correct_option"),
                data.get("marks") in (None, ""),
            ])

            if has_any_value and required_missing:
                incomplete_forms.append(i)

        if incomplete_forms:
            messages.error(
                request,
                f"Please complete all fields for question(s): {', '.join(map(str, incomplete_forms))}."
            )
            return render(request, "school_admin/question_bank/form.html", {
                "formset": formset,
                "subjects": subjects,
                "classes": classes,
                "terms": terms,
                "sessions": sessions,
                "topic": topic_name,
                "option_letters": ['a', 'b', 'c', 'd'],
            })

    # ---------- SAVE ----------
        questions = formset.save(commit=False)

        for q in questions:

            q.equation = normalize_latex(q.equation)

            q.option_a_equation = normalize_latex(q.option_a_equation)
            q.option_b_equation = normalize_latex(q.option_b_equation)
            q.option_c_equation = normalize_latex(q.option_c_equation)
            q.option_d_equation = normalize_latex(q.option_d_equation)

            q.subject_id = selected_subject_id
            q.school_class_id = selected_class or None
            q.term = selected_term or ""
            q.session = selected_session or ""
            q.topic = topic_instance
            q.school = school
            q.created_by = getattr(user, "teacher_profile", None)
            q.save()

        messages.success(request, "Questions saved successfully!")
        return redirect("school_admin:question_bank_list")


    else:
        formset = QuestionFormSet(
            queryset=QuestionBank.objects.none(),
            user=request.user
        )

    return render(request, "school_admin/question_bank/form.html", {
        "formset": formset,
        "subjects": subjects,
        "classes": classes,
        "terms": terms,
        "sessions": sessions,
        "topic": topic,
        "option_letters": ['a', 'b', 'c', 'd'],
    })










# -------------------------
# Update Question in Bank
# ------------------------

@login_required
@user_passes_test(is_admin)
def question_bank_update(request, pk):
    user = request.user

    # Get the question to edit
    question = get_object_or_404(QuestionBank, pk=pk)

    # Permission check
    if hasattr(user, "school_admin_profile"):
        school = user.school_admin_profile.school
    elif hasattr(user, "teacher_profile"):
        school = user.teacher_profile.school
    else:
        raise PermissionDenied("You do not have permission to edit this question.")

    # Dropdown data (optional, for display only)
    subjects = Subject.objects.filter(school=school)
    classes = SchoolClass.objects.filter(school=school)
    topics = Topic.objects.filter(school=school)
    terms = ['1', '2', '3']
    sessions = SESSION_LIST

    if request.method == "POST":
        form = QuestionBankForm(request.POST, request.FILES, instance=question)

        if form.is_valid():
            q = form.save(commit=False)

            # ✅ Do NOT update subject, class, term, session
            # They were already captured during creation
            q.school = school  # Keep school
            q.save()

            messages.success(request, "Question updated successfully.")
            return redirect("school_admin:question_bank_list")
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = QuestionBankForm(instance=question)

    return render(request, "school_admin/question_bank/form_single.html", {
        "form": form,
        "subjects": subjects,
        "classes": classes,
        "terms": terms,
        "sessions": sessions,
        "topics": topics,
        "edit_mode": True,
    })





# -------------------------
# Delete Question in Bank
# -------------------------
@login_required
@user_passes_test(is_admin)
def question_bank_delete(request, question_id):
    user = request.user

    # Determine profile and allowed question
    if hasattr(user, "school_admin_profile"):
        question = get_object_or_404(
            QuestionBank,
            id=question_id,
            school=user.school_admin_profile.school
        )
    elif hasattr(user, "teacher_profile"):
        question = get_object_or_404(
            QuestionBank,
            id=question_id,
            created_by=user.teacher_profile
        )
    else:
        raise PermissionDenied("You do not have permission to delete this question.")

    if request.method == "POST":
        question.delete()
        messages.success(request, "Question deleted successfully!")
        return redirect("school_admin:question_bank_list")

    return render(request, "school_admin/question_bank/confirm_delete.html", {"question": question})






# -------------------------
# Import Questions into Exam
# -------------------------
from django.core.paginator import Paginator
from results.utils import SESSION_LIST

@login_required
@user_passes_test(is_admin)
def import_questions_to_exam(request, exam_id):
    user = request.user

    # ---------------- ROLE-BASED ACCESS ----------------
    if hasattr(user, "school_admin_profile"):
        school = user.school_admin_profile.school
        exam = get_object_or_404(CBTExam, id=exam_id, school=school)

        questions = QuestionBank.objects.filter(school=school).select_related("subject")
        subjects = Subject.objects.filter(school=school)
        classes = SchoolClass.objects.filter(school=school)

    elif hasattr(user, "teacher_profile"):
        teacher = user.teacher_profile
        school = teacher.school
        exam = get_object_or_404(CBTExam, id=exam_id, school=school)

        subjects = Subject.objects.filter(
            class_teachers__teacher=teacher
        ).distinct()

        classes = SchoolClass.objects.filter(
            subject_teachers__teacher=teacher
        ).distinct()

        questions = QuestionBank.objects.filter(
            created_by=teacher,
            subject__in=subjects
        ).select_related("subject")

    else:
        raise PermissionDenied("You do not have permission.")

    # ---------------- FILTERS ----------------
    subject_id = request.GET.get("subject")
    term = request.GET.get("term")
    session = request.GET.get("session")
    class_id = request.GET.get("class")
    topic_id = request.GET.get("topic")

    if subject_id:
        questions = questions.filter(subject_id=subject_id)

    if term:
        questions = questions.filter(term=term)

    if session:
        questions = questions.filter(session=session)

    if topic_id:
        questions = questions.filter(topic_id=topic_id)

    if class_id:
        questions = questions.filter(school_class_id=class_id)

    # ---------------- PAGINATION ----------------
    paginator = Paginator(questions.order_by("-id"), 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    # ---------------- IMPORTED IDS ----------------
    imported_ids = set(
        CBTQuestion.objects.filter(exam=exam)
        .values_list("source_question_id", flat=True)
    )

    # ---------------- IMPORT ----------------
    if request.method == "POST":
        selected_ids = request.POST.getlist("questions")
        selected_questions = questions.filter(id__in=selected_ids)

        created = 0

        for q in selected_questions:
            if q.id not in imported_ids:
                CBTQuestion.objects.create(
                    exam=exam,
                    source_question=q,
                    text=q.text,
                    equation=q.equation,
                    diagram=q.diagram,

                    option_a=q.option_a,
                    option_a_equation=q.option_a_equation,
                    option_a_diagram=q.option_a_diagram,

                    option_b=q.option_b,
                    option_b_equation=q.option_b_equation,
                    option_b_diagram=q.option_b_diagram,

                    option_c=q.option_c,
                    option_c_equation=q.option_c_equation,
                    option_c_diagram=q.option_c_diagram,

                    option_d=q.option_d,
                    option_d_equation=q.option_d_equation,
                    option_d_diagram=q.option_d_diagram,

                    correct_option=q.correct_option,
                    marks=q.marks
                )
                created += 1

        messages.success(request, f"{created} question(s) imported.")
        return redirect(
            "school_admin:preview_questions",
            school_id=exam.school.id,
            exam_id=exam.id
        )

    topics = Topic.objects.filter(school=school)
    if subject_id:
        topics = topics.filter(subject_id=subject_id)

    return render(request, "school_admin/question_bank/import.html", {
        "exam": exam,
        "questions": page_obj,
        "page_obj": page_obj,
        "subjects": subjects,
        "classes": classes,
        "topics": topics,
        "sessions": SESSION_LIST,
        "imported_ids": imported_ids,
    })







from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from students.models import Student
from results.models import Score, Subject, Psychomotor, Affective, ResultComment
from accounts.models import School



@login_required
@user_passes_test(lambda u: u.is_superadmin or hasattr(u, 'school'))
def result_dashboard(request, school_id):
    """
    School admin dashboard to view all student results:
    Scores, Psychomotor, Affective, and Result Comments.
    """
    school = get_object_or_404(School, id=school_id)

    # Permission check
    if not (request.user.is_superadmin or getattr(request.user, 'school', None) == school):
        return redirect('accounts:portal_selection')

    # Fetch students in the school
    students = Student.objects.filter(school=school)

    # Aggregate all related data in one dictionary for clarity
    data = {
        'school': school,
        'students': students,
        'scores': Score.objects.filter(student__in=students).select_related('subject', 'student'),
        'psychomotors': Psychomotor.objects.filter(student__in=students),
        'affectives': Affective.objects.filter(student__in=students),
        'result_comments': ResultComment.objects.filter(student__in=students),
    }

    return render(request, 'school_admin/results/result_dashboard.html', data)



# -----------------------------
# Helper
# -----------------------------
def is_school_admin(user):
    return getattr(user, 'is_admin', False) or getattr(user, 'is_superadmin', False)

# -----------------------------
# SCORE LIST
# -----------------------------
@login_required
def score_list(request, school_id):
    school = get_object_or_404(School, id=school_id)
    scores = Score.objects.filter(school=school).select_related('student', 'subject')
    return render(request, 'school_admin/results/score_list.html', {'scores': scores, 'school': school})

# -----------------------------
# CREATE/EDIT SCORE
# -----------------------------
@login_required
def score_create_edit(request, school_id, score_id=None):
    school = get_object_or_404(School, id=school_id)
    score = get_object_or_404(Score, id=score_id) if score_id else None
    students = Student.objects.filter(school=school)
    subjects = Subject.objects.filter(school=school)
    current_session = "2025/2026"  # Or fetch from system settings

    if request.method == "POST":
        student_id = request.POST.get("student_id")
        subject_id = request.POST.get("subject_id")
        ca = float(request.POST.get("ca") or 0)
        exam = float(request.POST.get("exam") or 0)
        session = request.POST.get("session")
        term = request.POST.get("term")
        student = get_object_or_404(Student, id=student_id)
        subject = get_object_or_404(Subject, id=subject_id)

        if score:
            score.student = student
            score.subject = subject
            score.ca = ca
            score.exam = exam
            score.session = session
            score.term = term
            score.save()
        else:
            Score.objects.create(
                student=student,
                subject=subject,
                ca=ca,
                exam=exam,
                session=session,
                term=term,
                school=school
            )
        return redirect('school_admin:score_list', school_id=school.id)

    return render(request, 'school_admin/results/score_edit.html', {
        'score': score,
        'students': students,
        'subjects': subjects,
        'school': school,
        'current_session': current_session
    })

# -----------------------------
# DELETE SCORE
# -----------------------------
@login_required
def score_delete(request, score_id):
    score = get_object_or_404(Score, id=score_id)
    school_id = score.school.id
    score.delete()
    return redirect('school_admin:score_list', school_id=school_id)


@login_required
def psychomotor_list(request, school_id):
    school = get_object_or_404(School, id=school_id)
    records = Psychomotor.objects.filter(school=school).select_related('student')
    return render(request, 'school_admin/results/psychomotor_list.html', {'records': records, 'school': school})

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from students.models import Student
from accounts.models import School
from results.models import Psychomotor, Affective

# ---------------------------
# Generic create/edit helper
# ---------------------------
def create_edit_domain(request, school_id, model_class, template_name, fields, record_id=None):
    school = get_object_or_404(School, id=school_id)
    record = get_object_or_404(model_class, id=record_id) if record_id else None
    students = Student.objects.filter(school=school)
    current_session = "2025/2026"  # Or fetch dynamically from system settings

    if request.method == "POST":
        student = get_object_or_404(Student, id=request.POST.get("student_id"))
        term = request.POST.get("term")
        session = request.POST.get("session")
        data = {k: int(request.POST.get(k) or 0) for k in fields}

        if record:
            for k, v in data.items():
                setattr(record, k, v)
            record.student = student
            record.term = term
            record.session = session
            record.save()
        else:
            model_class.objects.create(student=student, school=school, term=term, session=session, **data)

        # Redirect based on model type
        if model_class == Psychomotor:
            return redirect('school_admin:psychomotor_list', school_id=school.id)
        elif model_class == Affective:
            return redirect('school_admin:affective_list', school_id=school.id)

    return render(request, template_name, {
        'record': record,
        'students': students,
        'school': school,
        'current_session': current_session,
        'fields': fields
    })


# ---------------------------
# Specific views using helper
# ---------------------------
@login_required
def psychomotor_create_edit(request, school_id, record_id=None):
    fields = ['neatness','agility','creativity','sports','handwriting']
    return create_edit_domain(
        request, school_id,
        model_class=Psychomotor,
        template_name='school_admin/results/edit_psychomotor.html',
        fields=fields,
        record_id=record_id
    )

@login_required
def affective_create_edit(request, school_id, record_id=None):
    fields = ['punctuality','cooperation','behavior','attentiveness','perseverance']
    return create_edit_domain(
        request, school_id,
        model_class=Affective,
        template_name='school_admin/results/edit_affective.html',
        fields=fields,
        record_id=record_id
    )

@login_required
def psychomotor_delete(request, record_id):
    record = get_object_or_404(Psychomotor, id=record_id)
    school_id = record.school.id
    record.delete()
    return redirect('school_admin:psychomotor_list', school_id=school_id)



@login_required
def affective_list(request, school_id):
    school = get_object_or_404(School, id=school_id)
    records = Affective.objects.filter(school=school).select_related('student')
    return render(request, 'school_admin/results/affective_list.html', {'records': records, 'school': school})


@login_required
def affective_delete(request, record_id):
    record = get_object_or_404(Affective, id=record_id)
    school_id = record.school.id
    record.delete()
    return redirect('school_admin:affective_list', school_id=school_id)


from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from accounts.models import School
from students.models import Student
from results.models import ResultComment

# ---------------------------
# Helper: check school admin
# ---------------------------
def is_school_admin(user):
    return getattr(user, 'is_admin', False) or getattr(user, 'is_superadmin', False)

# ---------------------------
# List Result Comments
# ---------------------------
@login_required
@user_passes_test(is_school_admin)
def result_comment_list(request, school_id):
    school = get_object_or_404(School, id=school_id)
    students = Student.objects.filter(school=school)
    comments = ResultComment.objects.filter(student__in=students)
    return render(request, 'school_admin/results/result_comment_list.html', {
        'school': school,
        'result_comments': comments,
    })

# ---------------------------
# Create / Edit Result Comment
# ---------------------------
@login_required
def result_comment_create_edit(request, school_id, comment_id=None):
    school = get_object_or_404(School, id=school_id)
    comment = get_object_or_404(ResultComment, id=comment_id) if comment_id else None
    students = Student.objects.filter(school=school)

    if request.method == "POST":
        student = get_object_or_404(Student, id=request.POST.get("student_id"))
        text = request.POST.get("comment", "").strip()

        if comment:
            comment.student = student
            comment.comment = text
            comment.save()
        else:
            ResultComment.objects.create(student=student, school=school, comment=text)

        return redirect('school_admin:result_comment_list', school_id=school.id)

    return render(request, 'school_admin/results/edit_result_comment.html', {
        'comment': comment,
        'students': students,
        'school': school
    })

# ---------------------------
# Delete Result Comment
# ---------------------------
@login_required
def result_comment_delete(request, comment_id):
    comment = get_object_or_404(ResultComment, id=comment_id)
    school_id = comment.school.id
    comment.delete()
    return redirect('school_admin:result_comment_list', school_id=school_id)



from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from notes.models import LessonNote, NoteCategory, SchoolClass, LessonNoteSubmission
from .forms import LessonNoteForm
from accounts.models import School

# ---------------------------
# School admin: List notes
# ---------------------------

@login_required
@user_passes_test(
    lambda u: u.is_superadmin or getattr(u, 'school', None) is not None
)
def lessonnote_list(request):
    user = request.user
    school = getattr(user, 'school', None)

    # Superadmin sees all notes
    if user.is_superadmin:
        notes = LessonNote.objects.all()
    else:
        # School admin sees only their school's notes
        notes = LessonNote.objects.filter(school=school)

    return render(
        request,
        'school_admin/notes/lessonnote_list.html',
        {'notes': notes}
    )
# ---------------------------
# Create/Edit note
# ---------------------------

@login_required
@user_passes_test(lambda u: u.is_superadmin or hasattr(u, 'school'))
def lessonnote_create_edit(request, pk=None):
    if pk:
        note = get_object_or_404(LessonNote, pk=pk)
    else:
        note = None

    if request.method == 'POST':
        form = LessonNoteForm(request.POST, request.FILES, instance=note)
        if form.is_valid():
            obj = form.save(commit=False)
            if not obj.school_id:
                obj.school = getattr(request.user, 'school', None)
            obj.save()
            form.save_m2m()
            return redirect('school_admin:lessonnote_list')
    else:
        form = LessonNoteForm(instance=note)

    return render(request, 'school_admin/notes/lessonnote_form.html', {'form': form, 'note': note})

# ---------------------------
# Delete note
# ---------------------------
@login_required
@user_passes_test(lambda u: u.is_superadmin or hasattr(u, 'school'))
def lessonnote_delete(request, pk):
    note = get_object_or_404(LessonNote, pk=pk)
    if request.method == 'POST':
        note.delete()
        return redirect('school_admin:lessonnote_list')
    return render(request, 'school_admin/notes/lessonnote_delete_confirm.html', {'note': note})




@login_required
def lesson_dashboard(request, school_id):
    """
    School admin dashboard for lesson notes:
    - Shows all notes for the given school
    - Maps submissions per note for template display
    """

    user = request.user
    school = get_object_or_404(School, id=school_id)

    # Permission check: only superadmin or school admin
    if not (user.is_superadmin or getattr(user, 'school', None) == school):
        raise Http404("Not allowed")

    # Fetch all lesson notes for this school
    notes = LessonNote.objects.filter(school=school).order_by('-publish_date')

    # Fetch all submissions related to these notes
    submissions = LessonNoteSubmission.objects.filter(
        note__in=notes
    ).select_related('note', 'student', 'graded_by')

    # Map submissions by note ID for easy template lookup
    subs_map = {}
    for sub in submissions:
        subs_map.setdefault(sub.note_id, []).append(sub)

    context = {
        'school': school,
        'notes': notes,
        'subs_map': subs_map,
    }

    return render(request, 'school_admin/notes/lessonnote_dashboard.html', context)



from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.http import Http404
from assignments.models import Assignment, AssignmentSubmission
from assignments.forms import AssignmentForm
from accounts.models import School
from django.contrib import messages

# ------------------------
# List assignments for a school
# ------------------------
@portal_required("assignments")
@login_required
def assignment_list(request, school_id):
    school = get_object_or_404(School, id=school_id)
    user = request.user

    # Only superadmin or school admin
    if not (user.is_superadmin or getattr(user, 'school', None) == school):
        raise Http404("Not allowed")

    assignments = Assignment.objects.filter(school=school).order_by('-created_on')
    return render(request, 'school_admin/assignments/assignment_list.html', {
        'school': school,
        'assignments': assignments
    })

# ------------------------
# Create or edit assignment
# ------------------------
@login_required
def assignment_create_edit(request, school_id, pk=None):
    school = get_object_or_404(School, id=school_id)
    user = request.user
    if not (user.is_superadmin or getattr(user, 'school', None) == school):
        raise Http404("Not allowed")

    assignment = get_object_or_404(Assignment, pk=pk, school=school) if pk else None

    if request.method == 'POST':
        form = AssignmentForm(request.POST, request.FILES, instance=assignment)
        # Restrict classes to this school (use correct field name)
        form.fields['classes'].queryset = SchoolClass.objects.filter(school=school)

        

        if form.is_valid():

            try:
                obj = form.save(commit=False)
                obj.school = school
                obj.save()
                form.save_m2m()

                messages.success(
                    request,
                    "Assignment saved successfully."
                )

                return redirect(
                    'school_admin:assignment_list',
                    school_id=school.id
                )

            except Exception as e:

                messages.error(
                    request,
                    f"Upload failed: {str(e)}"
                )
            return redirect('school_admin:assignment_list', school_id=school.id)
    else:
        form = AssignmentForm(instance=assignment)
        # Restrict classes to this school (use correct field name)
        form.fields['classes'].queryset = SchoolClass.objects.filter(school=school)

    return render(request, 'school_admin/assignments/assignment_form.html', {
        'form': form,
        'school': school,
        'assignment': assignment
    })


# ------------------------
# Delete assignment
# ------------------------
@login_required
def assignment_delete(request, school_id, pk):
    school = get_object_or_404(School, id=school_id)
    assignment = get_object_or_404(Assignment, pk=pk, school=school)

    if request.method == 'POST':
        assignment.delete()
        return redirect('school_admin:assignment_list', school_id=school.id)

    return render(request, 'school_admin/assignments/assignment_delete_confirm.html', {
        'assignment': assignment,
        'school': school
    })

# ------------------------
# View submissions for a given assignment
# ------------------------
@login_required
def assignment_submissions(request, school_id, pk):
    school = get_object_or_404(School, id=school_id)
    assignment = get_object_or_404(Assignment, pk=pk, school=school)
    submissions = AssignmentSubmission.objects.filter(assignment=assignment).select_related('student', 'graded_by')

    return render(request, 'school_admin/assignments/assignment_submissions.html', {
        'school': school,
        'assignment': assignment,
        'submissions': submissions
    })


from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import Http404
from accounts.models import School
from assignments.models import Assignment, AssignmentSubmission

@login_required
def assignment_dashboard(request, school_id):
    user = request.user
    school = get_object_or_404(School, id=school_id)

    # Permission check: superadmin or school admin
    if not (user.is_superadmin or getattr(user, 'school', None) == school):
        raise Http404("Not allowed")

    # Fetch all assignments for this school
    assignments = Assignment.objects.filter(school=school).order_by('-created_on')

    # Fetch all submissions
    submissions = AssignmentSubmission.objects.filter(assignment__in=assignments).select_related('student', 'graded_by', 'assignment')

    # Map submissions by assignment ID for easy lookup
    sub_map = {}
    for sub in submissions:
        sub_map.setdefault(sub.assignment_id, []).append(sub)

    context = {
        'school': school,
        'assignments': assignments,
        'sub_map': sub_map,
    }

    return render(request, 'school_admin/assignments/assignment_dashboard.html', context)


from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from django.db.models import Count
from django.utils.dateparse import parse_date

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from django.db.models import Count
from django.utils.dateparse import parse_date
import json

from accounts.models import School
from students.models import Student, SchoolClass
from attendance.models import Attendance
from django.db.models import Count
from django.http import JsonResponse
from results.utils import SESSION_CHOICES
from results.models import Score

# -------------------------
# Correct permission check
# -------------------------
def school_admin_required(user):
    return hasattr(user, "is_schooladmin") and user.is_schooladmin

@portal_required("attendance")
@login_required
def attendance_list(request, school_id):

    school = get_object_or_404(School, id=school_id)

    # ------------------------------------------------
    # ROLE-BASED ACCESS
    # ------------------------------------------------
    teacher_classes = None

    # SCHOOL ADMIN
    if school_admin_required(request.user):

        records = Attendance.objects.filter(
            school=school
        ).select_related(
            "student",
            "student__school_class"
        )

        classes = SchoolClass.objects.filter(
            school=school
        )

        students = Student.objects.filter(
            school=school
        )

    # TEACHER
    elif hasattr(request.user, "teacher_profile"):

        teacher = request.user.teacher_profile
        teacher_classes = teacher.classes.filter(
            school=school
        )

        records = Attendance.objects.filter(
            school=school,
            student__school_class__in=teacher_classes
        ).select_related(
            "student",
            "student__school_class"
        )

        classes = teacher_classes

        students = Student.objects.filter(
            school=school,
            school_class__in=teacher_classes
        )

    else:
        raise PermissionDenied

    # ------------------------------------------------
    # FILTERS
    # ------------------------------------------------
    selected_class = request.GET.get("class") or ""
    selected_session = request.GET.get("session") or ""
    selected_term = request.GET.get("term") or ""
    selected_student = request.GET.get("student") or ""
    selected_status = request.GET.get("status") or ""
    start_date = request.GET.get("start_date") or ""
    end_date = request.GET.get("end_date") or ""

    if selected_class:
        records = records.filter(
            student__school_class_id=selected_class
        )

    if selected_session:
        records = records.filter(
            session=selected_session
        )

    if selected_term:
        records = records.filter(
            term=selected_term
        )

    if selected_student:
        records = records.filter(
            student_id=selected_student
        )

    if selected_status:
        records = records.filter(
            status=selected_status
        )

    if start_date:
        records = records.filter(
            date__gte=parse_date(start_date)
        )

    if end_date:
        records = records.filter(
            date__lte=parse_date(end_date)
        )

    # ------------------------------------------------
    # CHART DATA
    # ------------------------------------------------
    daily_chart = (
        records.values("date")
        .annotate(total=Count("id"))
        .order_by("date")
    )

    status_chart = (
        records.values("status")
        .annotate(total=Count("id"))
    )

    class_chart = (
        records.values(
            "student__school_class__name"
        )
        .annotate(total=Count("id"))
    )

    context = {
        "school": school,
        "records": records,
        "classes": classes,
        "students": students,

        "sessions": SESSION_LIST,
        "terms": [t[0] for t in Score.TERM_CHOICES],

        "selected_class": selected_class,
        "selected_session": selected_session,
        "selected_term": selected_term,
        "selected_student": selected_student,
        "selected_status": selected_status,
        "start_date": start_date,
        "end_date": end_date,

        "daily_chart": json.dumps(
            list(daily_chart),
            default=str
        ),
        "status_chart": json.dumps(
            list(status_chart)
        ),
        "class_chart": json.dumps(
            list(class_chart)
        ),
    }

    return render(
        request,
        "school_admin/attendance/admin_list.html",
        context
    )



# ----------------------------------------
# ADMIN: CREATE ATTENDANCE
# ----------------------------------------

from accounts.models import School
from students.models import Student
from attendance.models import Attendance
from attendance.forms import AttendanceForm


# ---------------------------------------------------------
# CREATE ATTENDANCE
# ---------------------------------------------------------
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required

from attendance.models import Attendance
from students.models import Student, SchoolClass
from attendance.forms import AttendanceForm

@portal_required("attendance")
@login_required
def attendance_create(request, school_id):

    school = get_object_or_404(
        School,
        id=school_id
    )

    teacher_classes = None
    selected_class = None

    # =========================================
    # GET SELECTED CLASS FROM DASHBOARD
    # =========================================

    selected_class_id = request.GET.get("class")

    if not selected_class_id and request.method == "POST":
        selected_class_id = request.POST.get("school_class")

    # =========================================
    # SCHOOL ADMIN
    # =========================================

    if school_admin_required(request.user):

        if selected_class_id:

            selected_class = get_object_or_404(
                SchoolClass,
                id=selected_class_id,
                school=school
            )

        form = AttendanceForm(
            request.POST or None,
            school=school,
            selected_class=selected_class
        )

        marked_by = None

    # =========================================
    # TEACHER
    # =========================================

    elif hasattr(request.user, "teacher_profile"):

        teacher = request.user.teacher_profile

        teacher_classes = teacher.classes.filter(
            school=school
        )

        # -----------------------------------------
        # Verify selected class belongs to teacher
        # -----------------------------------------

        if selected_class_id:

            selected_class = get_object_or_404(
                teacher_classes,
                id=selected_class_id
            )

        # -----------------------------------------
        # Build form
        # -----------------------------------------

        form = AttendanceForm(
            request.POST or None,
            school=school,
            class_queryset=teacher_classes,
            selected_class=selected_class
        )

        marked_by = request.user

    else:

        raise PermissionDenied

    # =========================================
    # SAVE
    # =========================================

    if request.method == "POST":

        if form.is_valid():

            school_class = form.cleaned_data[
                "school_class"
            ]

            students = form.cleaned_data[
                "students"
            ]

            # =====================================
            # TEACHER SECURITY
            # =====================================

            if teacher_classes is not None:

                if not teacher_classes.filter(
                    id=school_class.id
                ).exists():

                    raise PermissionDenied

            # =====================================
            # STUDENT SECURITY
            # =====================================

            students = students.filter(
                school=school,
                school_class=school_class
            )

            session = form.cleaned_data[
                "session"
            ]

            term = form.cleaned_data[
                "term"
            ]

            date = form.cleaned_data[
                "date"
            ]

            status = form.cleaned_data[
                "status"
            ]

            remarks = form.cleaned_data[
                "remarks"
            ]

            # =====================================
            # SAVE ATTENDANCE
            # =====================================

            for student in students:

                Attendance.objects.create(
                    student=student,
                    date=date,
                    status=status,
                    remarks=remarks,
                    school=school,
                    session=session,
                    term=term,
                    marked_by=marked_by,
                )

            messages.success(
                request,
                "Attendance saved successfully."
            )

            return redirect(
                "school_admin:admin_attendance_list",
                school_id=school.id
            )

    # =========================================
    # RENDER
    # =========================================

    return render(
        request,
        "school_admin/attendance/admin_form.html",
        {
            "form": form,
            "school": school,
            "teacher_classes": teacher_classes,
            "selected_class": selected_class,
        }
    )


from django.http import JsonResponse

from django.http import JsonResponse
from django.core.exceptions import PermissionDenied


@login_required
def load_students(request, class_id):

    cls = get_object_or_404(
        SchoolClass,
        id=class_id
    )

    if school_admin_required(request.user):

        students = Student.objects.filter(
            school=cls.school,
            school_class=cls
        )

    elif hasattr(request.user, "teacher_profile"):

        teacher = request.user.teacher_profile

        if not teacher.classes.filter(
            id=class_id,
            school=cls.school
        ).exists():
            raise PermissionDenied

        students = Student.objects.filter(
            school=cls.school,
            school_class=cls
        )

    else:
        raise PermissionDenied

    data = {
        "students": [
            {
                "id": s.id,
                "name": (
                    s.user.get_full_name()
                    or s.admission_no
                )
            }
            for s in students
        ]
    }

    return JsonResponse(data)

# ---------------------------------------------------------
# EDIT ATTENDANCE
# ---------------------------------------------------------
from attendance.forms import AttendanceEditForm


@login_required
def attendance_edit(request, school_id, record_id):

    school = get_object_or_404(
        School,
        id=school_id
    )

    record = get_object_or_404(
        Attendance,
        id=record_id,
        school=school
    )

    teacher_classes = None

    # -----------------------------------
    # ADMIN
    # -----------------------------------
    if school_admin_required(request.user):

        pass

    # -----------------------------------
    # TEACHER
    # -----------------------------------
    elif hasattr(request.user, "teacher_profile"):

        teacher = request.user.teacher_profile

        teacher_classes = teacher.classes.filter(
            school=school
        )

        if record.student.school_class not in teacher_classes:
            raise PermissionDenied

    else:
        raise PermissionDenied

    # -----------------------------------
    # FORM
    # -----------------------------------
    if request.method == "POST":

        form = AttendanceEditForm(
            request.POST,
            instance=record,
            school=school
        )

        if form.is_valid():

            updated_record = form.save(
                commit=False
            )

            # School security
            if updated_record.student.school_id != school.id:
                raise PermissionDenied

            # Teacher security
            if teacher_classes is not None:

                if (
                    updated_record.student.school_class
                    not in teacher_classes
                ):
                    raise PermissionDenied

            updated_record.save()

            messages.success(
                request,
                "Attendance updated successfully."
            )

            return redirect(
                "school_admin:admin_attendance_list",
                school_id=school.id
            )

    else:

        form = AttendanceEditForm(
            instance=record,
            school=school
        )

    # Restrict teacher student choices
    if teacher_classes is not None:

        form.fields["student"].queryset = Student.objects.filter(
            school_class__in=teacher_classes
        )

    return render(
        request,
        "school_admin/attendance/admin_form.html",
        {
            "form": form,
            "school": school,
            "record": record,
            "is_edit": True,
        }
    )


# ---------------------------------------------------------
# DELETE ATTENDANCE
# ---------------------------------------------------------
@login_required
def attendance_delete(request, school_id, record_id):

    school = get_object_or_404(
        School,
        id=school_id
    )

    record = get_object_or_404(
        Attendance,
        id=record_id,
        school=school
    )

    # -----------------------------------
    # ADMIN
    # -----------------------------------
    if school_admin_required(request.user):

        pass

    # -----------------------------------
    # TEACHER
    # -----------------------------------
    elif hasattr(request.user, "teacher_profile"):

        teacher = request.user.teacher_profile

        if not teacher.classes.filter(
            id=record.student.school_class_id
        ).exists():
            raise PermissionDenied

    else:
        raise PermissionDenied

    # -----------------------------------
    # DELETE
    # -----------------------------------
    if request.method == "POST":

        record.delete()

        messages.success(
            request,
            "Attendance deleted successfully."
        )

        return redirect(
            "school_admin:admin_attendance_list",
            school_id=school.id
        )

    return render(
        request,
        "school_admin/attendance/admin_confirm_delete.html",
        {
            "record": record,
            "school": school,
        }
    )



from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib import messages

from accounts.models import School, Teacher

from .forms import TeacherForm



def school_admin_required(user):
    return hasattr(user, 'role') and user.role == 'schooladmin'

from django.db.models import Count
from django.http import JsonResponse

@login_required
def teacher_list(request, school_id):
    if not school_admin_required(request.user):
        raise PermissionDenied

    school = get_object_or_404(School, id=school_id)

    # Filters
    selected_class = request.GET.get('class', None)
    selected_subject = request.GET.get('subject', None)

    teachers = Teacher.objects.filter(school=school).prefetch_related('classes', 'subjects')

    if selected_class:
        teachers = teachers.filter(classes__id=selected_class)
    if selected_subject:
        teachers = teachers.filter(subjects__id=selected_subject)

    # Classes for filter dropdown
    classes = SchoolClass.objects.filter(school=school).order_by("name")

    # Subjects for filter dropdown
    subjects = []
    for t in teachers:
        for s in t.subjects.all():
            if s not in subjects:
                subjects.append(s)

    # Chart: Teachers per Class
    class_chart = teachers.values('classes__name').annotate(total=Count('id'))

    # Chart: Teachers per Subject
    subject_chart = teachers.values('subjects__name').annotate(total=Count('id'))

    context = {
        "school": school,
        "teachers": teachers,
        "classes": classes,
        "subjects": subjects,
        "selected_class": selected_class,
        "selected_subject": selected_subject,
        "class_chart": list(class_chart),
        "subject_chart": list(subject_chart),
    }
    return render(request, "school_admin/teachers/admin_list.html", context)


# ------------------- CREATE TEACHER -------------------
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from .forms import TeacherForm


# ------------------- CREATE TEACHER -------------------
@login_required
@user_passes_test(lambda u: is_schooladmin(u) or is_superadmin(u))
@transaction.atomic
def teacher_create(request, school_id):
    school = get_object_or_404(School, id=school_id)

    if request.method == "POST":
        form = TeacherForm(
            request.POST,
            request.FILES,
            school=school
        )

        if form.is_valid():
            teacher = form.save()
            messages.success(
                request,
                f"Teacher '{teacher.user.get_full_name()}' created successfully."
            )
            return redirect(
                "school_admin:teacher_list",
                school_id=school.id
            )
    else:
        # ✅ GET request — always initialize form
        form = TeacherForm(school=school)

    return render(
        request,
        "school_admin/teachers/admin_form.html",
        {
            "form": form,
            "school": school,
        },
    )


# ------------------- EDIT TEACHER -------------------
@login_required
@user_passes_test(lambda u: is_schooladmin(u) or is_superadmin(u))
@transaction.atomic
def teacher_edit(request, school_id, teacher_id):
    school = request.user.school_admin_profile.school
    teacher = get_object_or_404(Teacher, id=teacher_id, school=school)

    if request.method == "POST":
        form = TeacherForm(
            request.POST,
            request.FILES,
            instance=teacher,
            is_edit=True,
            school=school
        )

        if form.is_valid():
            form.save()
            messages.success(
                request,
                f"Teacher '{teacher.user.get_full_name()}' updated successfully."
            )
            return redirect(
                "school_admin:teacher_list",
                school_id=school.id
            )
    else:
        # ✅ GET request — always initialize form
        form = TeacherForm(
            instance=teacher,
            is_edit=True,
            school=school
        )

    return render(
        request,
        "school_admin/teachers/admin_form.html",
        {
            "form": form,
            "teacher": teacher,
            "school": school,
            "is_create": False,
        },
    )





# DELETE
@login_required
def teacher_delete(request, school_id, teacher_id):
    if not school_admin_required(request.user):
        raise PermissionDenied
    school = get_object_or_404(School, id=school_id)
    teacher = get_object_or_404(Teacher, id=teacher_id, school=school)

    if request.method == "POST":
        teacher.delete()
        messages.success(request, "Teacher deleted successfully.")
        return redirect("school_admin:teacher_list", school_id=school.id)

    return render(request, "school_admin/teachers/admin_confirm_delete.html", {"teacher": teacher, "school": school})



from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef



@login_required
def block_unblock_students(request, school_id):
    school = get_object_or_404(School, id=school_id)

    # -------------------------------------------------
    # BASE STUDENT QUERY
    # -------------------------------------------------
    students = Student.objects.filter(
        school=school
    )

    all_classes = SchoolClass.objects.filter(
        school=school
    ).order_by("name")

    class_filter = request.GET.get("class")
    name_filter = request.GET.get("search")
    session_filter = request.GET.get("session")
    term_filter = request.GET.get("term")
    result_type = request.GET.get("type", "term")

    # -------------------------------------------------
    # CLASS FILTER
    # -------------------------------------------------
    if class_filter:
        students = students.filter(
            school_class_id=class_filter
        )

    # -------------------------------------------------
    # STUDENT NAME FILTER
    # -------------------------------------------------
    if name_filter:
        students = students.filter(
            Q(user__first_name__icontains=name_filter) |
            Q(user__last_name__icontains=name_filter)
        )

    # -------------------------------------------------
    # SCORE FILTERS
    #
    # Exists avoids duplicate Student rows caused by
    # joining multiple Score records.
    # -------------------------------------------------
    if result_type == "term":

        if session_filter and term_filter:
            matching_scores = Score.objects.filter(
                student_id=OuterRef("pk"),
                session=session_filter,
                term=term_filter
            )

            students = students.filter(
                Exists(matching_scores)
            )

        elif session_filter:
            matching_scores = Score.objects.filter(
                student_id=OuterRef("pk"),
                session=session_filter
            )

            students = students.filter(
                Exists(matching_scores)
            )

        elif term_filter:
            matching_scores = Score.objects.filter(
                student_id=OuterRef("pk"),
                term=term_filter
            )

            students = students.filter(
                Exists(matching_scores)
            )

    elif result_type == "cumulative":

        if session_filter:
            matching_scores = Score.objects.filter(
                student_id=OuterRef("pk"),
                session=session_filter
            )

            students = students.filter(
                Exists(matching_scores)
            )

        else:
            matching_scores = Score.objects.filter(
                student_id=OuterRef("pk")
            )

            students = students.filter(
                Exists(matching_scores)
            )

    # -------------------------------------------------
    # ORDERING
    # -------------------------------------------------
    students = students.select_related(
        "user",
        "school_class"
    ).order_by(
        "user__first_name",
        "user__last_name",
        "id"
    )

    # -------------------------------------------------
    # BULK AND INDIVIDUAL ACTIONS
    #
    # IMPORTANT:
    # These actions use the complete filtered queryset,
    # NOT just the 20 students on the current page.
    # -------------------------------------------------
    if request.method == "POST":

        action = request.POST.get("action")
        student_id = request.POST.get("student_id")

        if action == "block_all":

            students.update(
                is_result_blocked=True,
                block_reason="Access blocked by admin"
            )

            messages.success(
                request,
                "All students matching the selected filters have been blocked."
            )

        elif action == "unblock_all":

            students.update(
                is_result_blocked=False,
                block_reason=""
            )

            messages.success(
                request,
                "All students matching the selected filters have been unblocked."
            )

        elif action in ["block", "unblock"] and student_id:

            student = get_object_or_404(
                Student,
                id=student_id,
                school=school
            )

            if action == "block":

                student.is_result_blocked = True
                student.block_reason = "Access blocked by admin"
                student.save()

                messages.success(
                    request,
                    f"{student.user.get_full_name()} is now blocked."
                )

            else:

                student.is_result_blocked = False
                student.block_reason = ""
                student.save()

                messages.success(
                    request,
                    f"{student.user.get_full_name()} is now unblocked."
                )

        # Preserve filters and current page after an action.
        query_string = request.GET.urlencode()

        redirect_url = request.path

        if query_string:
            redirect_url += "?" + query_string

        return redirect(redirect_url)

    # -------------------------------------------------
    # PAGINATION: 20 STUDENTS PER PAGE
    # -------------------------------------------------
    paginator = Paginator(students, 20)

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    # Remove page from the query string so pagination
    # can generate the next/previous page correctly.
    pagination_params = request.GET.copy()
    pagination_params.pop("page", None)

    pagination_query = pagination_params.urlencode()

    # -------------------------------------------------
    # CONTEXT
    # -------------------------------------------------
    context = {
        "school": school,
        "students": page_obj.object_list,
        "page_obj": page_obj,
        "paginator": paginator,
        "pagination_query": pagination_query,

        "all_classes": all_classes,
        "selected_class": class_filter,
        "search_value": name_filter,

        "sessions": SESSION_LIST,
        "selected_session": session_filter,
        "selected_term": term_filter,
    }

    return render(
        request,
        "school_admin/block_unblock_students.html",
        context
    )




from results.models import Score
from django.shortcuts import render, get_object_or_404, redirect
from students.models import Student
from results.models import Score, Psychomotor, Affective, ResultComment
from accounts.models import School
from django.contrib.auth.decorators import login_required
from django.forms import modelformset_factory
from .forms import ScoreForm
from results.utils import SESSION_LIST
from django.http import HttpResponseForbidden

# ------------------------
# LIST OF CLASSES
# ------------------------
# ------------------------
# CLASS LIST
# ------------------------
@login_required
def admin_class_list(request):
    # ✅ Get admin's school safely
    school = (
        getattr(request.user, "school", None)
        or getattr(getattr(request.user, "school_admin", None), "school", None)
    )

    if not school:
        return HttpResponseForbidden("You are not assigned to any school.")

    # ✅ Show only classes for this school
    classes = SchoolClass.objects.filter(school=school)

    sessions = SESSION_LIST
    selected_session = request.GET.get("session", "")
    selected_term = request.GET.get("term", "")

    context = {
        "classes": classes,
        "sessions": sessions,
        "selected_session": selected_session,
        "selected_term": selected_term,
    }
    return render(request, "school_admin/admin/class_list.html", context)






# ------------------------
# STUDENTS IN A CLASS
# ------------------------
@login_required
def admin_class_students(request, class_id):

    term = request.GET.get("term")
    session = request.GET.get("session")

    school_class = get_object_or_404(SchoolClass, id=class_id)

    # filter students belonging to this class
    students = Student.objects.filter(school_class=school_class)

    # pass selections so template links can include them
    return render(request, "school_admin/admin/class_students.html", {
        "class": school_class,
        "students": students,
        "term": term,
        "session": session,
        "sessions": SESSION_LIST,
    })


# ------------------------
# VIEW STUDENT RESULTS
# ------------------------
import io
import base64
import random
import qrcode
from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse, Http404
from django.template.loader import get_template
from django.utils import timezone
from xhtml2pdf import pisa
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.db.models import Sum, F

from django.db.models import Sum, Avg, Count

from django.shortcuts import get_object_or_404, redirect, render
from django.forms import modelformset_factory
from django.db.models import Sum, F
from results.models import grade_from_score_dynamic, ClassSubjectTeacher, ResultComment, ResultVerification
from results.views import _generate_qr_data_uri
from students.models import PromotionHistory
from accounts.models import SystemSetting
from finance.utils import get_next_term_begins


@login_required
def admin_student_results(request, student_id):
    student = get_object_or_404(Student, id=student_id)
    school = student.school

    term = request.GET.get("term")
    session = request.GET.get("session")

    if not term or not session:
        latest_score = Score.objects.filter(
            student=student
        ).order_by("-session").first()

        if latest_score:
            term = term or latest_score.term
            session = session or latest_score.session

    if session not in SESSION_LIST:
        raise ValueError(f"Invalid session supplied: {session}")

    next_term_begins = get_next_term_begins(
        school=school,
        session=session,
        term=term
    )

    promotion = (
        PromotionHistory.objects
        .filter(student=student, session__lte=session)
        .order_by("-promoted_on")
        .first()
    )

    # Use the actual examination class recorded against the student's scores,
# following build_student_result_context().
    score_exam_class_id = (
        Score.objects.filter(
            student=student,
            term=term,
            session=session,
            school=school,
            school_class__isnull=False
        )
        .values_list("school_class_id", flat=True)
        .first()
    )

    exam_class = (
        SchoolClass.objects.filter(
            id=score_exam_class_id,
            school=school
        ).first()
        if score_exam_class_id
        else (promotion.old_class if promotion else student.school_class)
    )

    base_class_size = Student.objects.filter(
        school_class=exam_class
    ).count()

    was_promoted_from_exam_class = PromotionHistory.objects.filter(
        student=student,
        old_class=exam_class,
        session=session
    ).exists()

    class_size_at_session = (
        base_class_size + 1
        if was_promoted_from_exam_class
        else base_class_size
    )

    scores_qs = Score.objects.filter(
        student=student,
        term=term,
        session=session
    ).select_related("subject", "school_class")

    cst_qs = ClassSubjectTeacher.objects.filter(
        school_class=exam_class,
        subject__in=[s.subject for s in scores_qs]
    ).select_related("teacher__user")

    cst_map = {
        cst.subject_id: (
            cst.teacher.user.get_full_name()
            if cst.teacher else "N/A"
        )
        for cst in cst_qs
    }

    is_ca_enabled = scores_qs.filter(ca__gt=0).exists()

    # -------------------------------------------------
    # Load grading settings using the same approach
    # as build_student_result_context()
    # -------------------------------------------------
    # -------------------------------------------------
# Class-specific grading settings
# -------------------------------------------------
    grade_settings_for_class = list(
        GradeSetting.objects.filter(
            school=school,
            SchoolClass=exam_class,
            min_score__isnull=False
        ).order_by("-min_score")
    )

    def get_result_grade(score):
        for setting in grade_settings_for_class:
            if setting.min_score <= score:
                return setting.grade

        return "F"

    # -------------------------------------------------
    # Build score list
    # -------------------------------------------------
    scores = []
    overall_total = 0

    for s in scores_qs:
        ca = s.ca or 0
        exam = s.exam or 0
        total = ca + exam

        overall_total += total

        scores.append({
            "id": s.id,
            "subject": s.subject.name,
            "ca": ca,
            "exam": exam,
            "total": total,
            "grade": get_result_grade(total),
            "teacher": cst_map.get(s.subject_id, "N/A"),
        })

    avg = overall_total / len(scores) if scores else 0

    best_subject = (
        max(scores, key=lambda x: x["total"])
        if scores else None
    )

    least_subject = (
        min(scores, key=lambda x: x["total"])
        if scores else None
    )

    # -------------------------------------------------
    # Ranking
    # -------------------------------------------------
    class_qs = Score.objects.filter(
        term=term,
        session=session,
        student__school_class=student.school_class
    ).values("student").annotate(
        total=Sum(F("ca") + F("exam"))
    )

    ranking = sorted(
        class_qs,
        key=lambda x: x["total"] or 0,
        reverse=True
    )

    position = next(
        (
            i for i, r in enumerate(ranking, start=1)
            if r["student"] == student.id
        ),
        None
    )

    class_size = len(ranking)

    # -------------------------------------------------
    # Formset
    # -------------------------------------------------
    ScoreFormSet = modelformset_factory(
        Score,
        form=ScoreForm,
        extra=0
    )

    if request.method == "POST":

        formset = ScoreFormSet(
            request.POST,
            queryset=scores_qs,
            form_kwargs={"show_ca": is_ca_enabled}
        )

        for s in scores_qs:
            ca_key = f"ca_{s.id}"
            exam_key = f"exam_{s.id}"

            if ca_key in request.POST:
                try:
                    s.ca = float(request.POST.get(ca_key, 0) or 0)
                except (TypeError, ValueError):
                    s.ca = 0

            if exam_key in request.POST:
                try:
                    s.exam = float(request.POST.get(exam_key, 0) or 0)
                except (TypeError, ValueError):
                    s.exam = 0

            s.save()

        psychomotor_obj, _ = Psychomotor.objects.get_or_create(
            student=student,
            term=term,
            session=session
        )

        for field in [
            "neatness",
            "agility",
            "creativity",
            "sports",
            "handwriting"
        ]:
            value = request.POST.get(field)
            if value:
                setattr(psychomotor_obj, field, int(value))

        psychomotor_obj.save()

        affective_obj, _ = Affective.objects.get_or_create(
            student=student,
            term=term,
            session=session
        )

        for field in [
            "punctuality",
            "cooperation",
            "behavior",
            "attentiveness",
            "perseverance"
        ]:
            value = request.POST.get(field)
            if value:
                setattr(affective_obj, field, int(value))

        affective_obj.save()

        rc, _ = ResultComment.objects.get_or_create(
            student=student,
            term=term,
            session=session,
            defaults={"school": school}
        )

        rc.teacher_comment = request.POST.get(
            "teacher_comment", ""
        )
        rc.principal_comment = request.POST.get(
            "principal_comment", ""
        )
        rc.save()

        return redirect(
            request.path + f"?term={term}&session={session}"
        )

    else:
        formset = ScoreFormSet(
            queryset=scores_qs,
            form_kwargs={"show_ca": is_ca_enabled}
        )

    # -------------------------------------------------
    # Other objects
    # -------------------------------------------------
    psychomotor = Psychomotor.objects.filter(
        student=student,
        term=term,
        session=session
    ).first()

    affective = Affective.objects.filter(
        student=student,
        term=term,
        session=session
    ).first()

    result_comment = ResultComment.objects.filter(
        student=student,
        term=term,
        session=session
    ).first()

    attendance_qs = Attendance.objects.filter(
        student=student,
        term=term,
        session=session
    )

    attendance_total = attendance_qs.count()
    attendance_present = attendance_qs.filter(
        status="present"
    ).count()

    attendance_percent = (
        round((attendance_present / attendance_total) * 100, 1)
        if attendance_total else 0
    )

    context = {
        "student": student,
        "school": school,
        "scores": scores,
        "next_term_begins": next_term_begins,
        "overall_total": overall_total,
        "avg": avg,
        "position": position,
        "class_size": class_size_at_session,
        "exam_class": exam_class,
        "best_subject": best_subject,
        "least_subject": least_subject,
        "psychomotor": psychomotor,
        "affective": affective,
        "psychomotor_fields": {
            "neatness": "Neatness",
            "agility": "Agility",
            "creativity": "Creativity",
            "sports": "Sports",
            "handwriting": "Handwriting",
        },
        "affective_fields": {
            "punctuality": "Punctuality",
            "cooperation": "Cooperation",
            "behavior": "Behavior",
            "attentiveness": "Attentiveness",
            "perseverance": "Perseverance",
        },
        "teacher_comment": (
            result_comment.teacher_comment
            if result_comment else ""
        ),
        "principal_comment": (
            result_comment.principal_comment
            if result_comment else ""
        ),
        "selected_term": term,
        "selected_session": session,
        "is_ca_enabled": is_ca_enabled,
        "formset": formset,
        "attendance_total": attendance_total,
        "attendance_present": attendance_present,
        "attendance_percent": attendance_percent,
        "grade_legend": grade_settings_for_class
    }

    return render(
        request,
        "school_admin/admin/student_results.html",
        context
    )






# ------------------------
# EDIT STUDENT SCORE
# ------------------------
@login_required
def admin_edit_score(request, score_id):
    score = get_object_or_404(Score, id=score_id)

    if request.method == "POST":
        form = ScoreForm(request.POST, instance=score)
        if form.is_valid():
            form.save()
            return redirect("admin-student-results", student_id=score.student.id)
    else:
        form = ScoreForm(instance=score)

    return render(request, "school_admin/admin/edit_score.html", {
        "form": form,
        "score": score
    })





@login_required
def admin_student_cumulative(request, student_id):
    student = get_object_or_404(Student, pk=student_id)
    school = student.school

    # Session selection
    selected_session = request.GET.get("session") or (SESSION_LIST[-1] if SESSION_LIST else "")
    if selected_session not in SESSION_LIST:
        selected_session = SESSION_LIST[-1] if SESSION_LIST else selected_session
    
    promotion = (
        PromotionHistory.objects
       .filter(student=student, session__lte=selected_session)
       .order_by('-promoted_on')
       .first()
    )

    exam_class = promotion.old_class if promotion else student.school_class
    # Use the same class-specific grading approach as
# build_student_result_context().
    grade_settings = list(
        GradeSetting.objects.filter(
            school=school
        ).order_by("-min_score")
    )

    grade_settings_for_class = [
        gs for gs in grade_settings
        if gs.SchoolClass_id == (
            exam_class.id if exam_class else None
        )
    ]

    grade_legend = [
        gs for gs in grade_settings_for_class
        if gs.min_score is not None
    ]

    def get_cumulative_grade(score):
        for setting in grade_settings_for_class:
            if (
                setting.min_score is not None
                and setting.min_score <= score
            ):
                return setting.grade

        return "F"
    base_class_size = Student.objects.filter(school_class=exam_class).count()
    

    was_promoted_from_exam_class = PromotionHistory.objects.filter(
        student=student,
        old_class=exam_class,
        session=selected_session
    ).exists()

    class_size_at_session = (
        base_class_size + 1 if was_promoted_from_exam_class else base_class_size
    )    

    TERM_KEYS = ["1", "2", "3"]
    TERM_LABEL = {"1": "First", "2": "Second", "3": "Third"}
    TERM_LABELS = [TERM_LABEL[k] for k in TERM_KEYS]

    next_term_begins = get_next_term_begins(
        school=school,
        session=selected_session
    )

    # --------------------- POST: SAVE CA/EXAM + COMMENTS ----------------------
    if request.method == "POST":
        # --- Save CA & Exam ---
        score_qs = Score.objects.filter(student=student, session=selected_session)
        for s in score_qs:
            ca_key = f"ca_{s.id}"
            exam_key = f"exam_{s.id}"

            if ca_key in request.POST:
                try:
                    s.ca = float(request.POST.get(ca_key, 0) or 0)
                except (TypeError, ValueError):
                    s.ca = 0

            if exam_key in request.POST:
                try:
                    s.exam = float(request.POST.get(exam_key, 0) or 0)
                except (TypeError, ValueError):
                    s.exam = 0

            s.save()

        # ------------------- FIXED COMMENT-SAVING BLOCK -----------------------
        rc = ResultComment.objects.filter(
            student=student, session=selected_session, term="cum"
        ).first()

        if not rc:
            rc = ResultComment.objects.filter(
                student=student, session=selected_session
            ).exclude(term="cum").order_by("-term").first()

        if not rc:
            rc = ResultComment.objects.create(
                student=student,
                school=student.school,
                session=selected_session,
                term="cum",
                teacher_comment="",
                principal_comment=""
            )

        rc.teacher_comment = request.POST.get("teacher_comment", "")
        rc.principal_comment = request.POST.get("principal_comment", "")
        rc.save()

        return redirect(request.path + f"?session={selected_session}")

    # ------------------- ALL OTHER LOGIC UNTOUCHED --------------------------
    cst_qs = ClassSubjectTeacher.objects.filter(
        school_class=student.school_class
    ).select_related("subject", "teacher__user")
    cst_map = {cst.subject_id: (cst.teacher.user.get_full_name() if cst.teacher else "N/A") for cst in cst_qs}
    class_subjects = [cst.subject for cst in cst_qs]

    score_subjects = Subject.objects.filter(scores__student=student, scores__session=selected_session).distinct()
    subject_set = {s.id: s for s in class_subjects}
    for s in score_subjects:
        subject_set.setdefault(s.id, s)
    subjects_objs = list(subject_set.values())

    subjects = {}
    show_ca = False
    for subj in subjects_objs:
        entry = {"subject": subj.name, "teacher": cst_map.get(subj.id, "N/A")}
        for term_label in TERM_LABELS:
            entry[term_label] = None

        score_qs = Score.objects.filter(student=student, subject=subj, session=selected_session)
        for sc in score_qs:
            label = TERM_LABEL.get(sc.term)
            if not label:
                continue
            ca = sc.ca or 0
            exam = sc.exam or 0
            total = ca + exam
            if ca > 0:
                show_ca = True
            entry[label] = {
                "id": sc.id,
                "ca": ca,
                "exam": exam,
                "total": total,
                "grade": get_cumulative_grade(total),
                "teacher": sc.teacher.user.get_full_name() if sc.teacher else cst_map.get(subj.id, "N/A"),
            }

        term_totals = [v["total"] for v in [entry[t] for t in TERM_LABELS] if v]
        avg = sum(term_totals)/len(term_totals) if term_totals else 0
        entry["Average"] = avg
        entry["AverageGrade"] = (
            get_cumulative_grade(avg)
            if term_totals else "N/A"
        )
        subjects[subj.name] = entry

    subject_avgs = [data["Average"] for data in subjects.values()]
    avg_total = sum(subject_avgs)/len(subject_avgs) if subject_avgs else 0
    overall_avg_grade = (
        get_cumulative_grade(avg_total)
        if subject_avgs else "N/A"
    )
    best_subject = max(subjects.items(), key=lambda kv: kv[1]["Average"])[0] if subjects else ""
    weak_subject = min(subjects.items(), key=lambda kv: kv[1]["Average"])[0] if subjects else ""
    overall_total = sum(subject_avgs)

    class_qs = Score.objects.filter(
        student__school_class=student.school_class, session=selected_session
    ).values("student").annotate(total=Sum(F("ca")+F("exam")))
    ranking = sorted(class_qs, key=lambda x: x["total"] or 0, reverse=True)
    position = next((i for i, r in enumerate(ranking, start=1) if r["student"] == student.id), None)
    class_size = len(ranking)

    psychomotor, affective = {}, {}
    for f in ["neatness","agility","creativity","sports","handwriting"]:
        psychomotor[f] = 0
    for f in ["punctuality","cooperation","behavior","attentiveness","perseverance"]:
        affective[f] = 0

    for tkey in TERM_KEYS:
        p = Psychomotor.objects.filter(student=student, session=selected_session, term=tkey).first()
        if p:
            psychomotor = {f: getattr(p,f,0) for f in psychomotor.keys()}
            break

    for tkey in TERM_KEYS:
        a = Affective.objects.filter(student=student, session=selected_session, term=tkey).first()
        if a:
            affective = {f: getattr(a,f,0) for f in affective.keys()}
            break

    rc = ResultComment.objects.filter(student=student, session=selected_session, term="cum").first()
    if not rc:
        rc = ResultComment.objects.filter(student=student, session=selected_session).order_by("-term").first()
    teacher_comment = rc.teacher_comment if rc else ""
    principal_comment = rc.principal_comment if rc else ""

    verification_obj = ResultVerification.objects.filter(student=student).first()
    if not verification_obj:
        verification_obj = ResultVerification.objects.create(
            student=student,
            school=student.school,
            valid=True
        )




    base = getattr(settings,"SITE_URL","/")
    verify_url = f"{base}/results/verify/{student.admission_no}/?token={verification_obj.verification_token}"
    qr_data_uri = _generate_qr_data_uri(verify_url, box_size=6) if "_generate_qr_data_uri" in globals() else ""
    principal_signature_url = getattr(school, "principal_signature", None)
    principal_signature_url = principal_signature_url.url if principal_signature_url else None

    # ⭐⭐⭐ ADDED: PROMOTION HISTORY ⭐⭐⭐
    promotion_history = list(
        PromotionHistory.objects.filter(student=student).order_by("-promoted_on")
    )

    context = {
        "student": student,
        "school": school,
        "next_term_begins": next_term_begins,
        "selected_session": selected_session,
        "available_sessions": SESSION_LIST,
        "terms": TERM_LABELS,
        "subjects": subjects,
        "avg_total": avg_total,
        "overall_avg_grade": overall_avg_grade,
        "overall_total": overall_total,
        "best_subject": best_subject,
        "weak_subject": weak_subject,
        "position": position,
        "class_size": class_size_at_session,
        "psychomotor": psychomotor,
        "affective": affective,
        "teacher_comment": teacher_comment,
        "principal_comment": principal_comment,
        "qr_data_uri": qr_data_uri,
        'photo_url': student.photo.url if student.photo else None,
        "principal_signature_url": principal_signature_url,
        "show_ca": show_ca,
        "exam_class": exam_class,
        "grade_legend": grade_legend,
        "promotion_history": promotion_history
    }

    return render(request, "school_admin/admin/student_cumulative_edit.html", context)


@login_required
def admin_class_cumulative(request, class_id):
    school_class = get_object_or_404(SchoolClass, id=class_id)
    selected_session = request.GET.get("session", SESSION_LIST[-1])

    students = Student.objects.filter(school_class=school_class)

    context = {
        "class": school_class,
        "students": students,
        "session": selected_session,
    }
    return render(request, "school_admin/admin/class_cumulative.html", context)



@login_required
def promote_students(request, class_id):
    user = request.user
    if not user.is_schooladmin:
        messages.error(request, "You are not authorized to perform this action.")
        return redirect("home")  # or another page

    school = user.school
    current_class = get_object_or_404(SchoolClass, id=class_id, school=school)

    # Use 'school_class' instead of 'current_class'
    students = Student.objects.filter(school_class=current_class)

    if request.method == "POST":
        selected_ids = request.POST.getlist("students")
        new_class_id = request.POST.get("new_class")
        session = request.POST.get("session")

        if not selected_ids:
            messages.error(request, "No students selected.")
            return redirect(request.path)

        new_class = get_object_or_404(SchoolClass, id=new_class_id, school=school)
        selected_students = Student.objects.filter(id__in=selected_ids)

        for student in selected_students:
            PromotionHistory.objects.create(
                student=student,
                session=session,
                old_class=student.school_class,
                new_class=new_class
            )
            student.promoted_from = student.school_class
            student.promoted_to = new_class
            student.school_class = new_class
            student.save()

        messages.success(request, "Selected students successfully promoted.")
        return redirect("school_admin:admin-class-list")
 
    all_classes = SchoolClass.objects.filter(school=school)

    return render(request, "school_admin/admin/promote_students.html", {
        "students": students,
        "current_class": current_class,
        "all_classes": all_classes,
        "sessions": SESSION_LIST,
    })




@login_required
def repeat_student(request, student_id):
    admin = request.user.schooladmin_profile
    school = admin.school

    student = get_object_or_404(Student, id=student_id, school=school)

    PromotionHistory.objects.create(
        student=student,
        session=SystemSetting.objects.first().current_session,
        old_class=student.current_class,
        new_class=student.current_class
    )

    messages.success(request, f"{student.full_name} marked as repeating class.")
    return redirect("class_list")




from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from results.models import ClassSubjectTeacher
from .forms import ClassSubjectTeacherForm
from results.utils import portal_required


@login_required
def class_subject_teacher_list(request, school_id):
    school = get_object_or_404(School, id=school_id)

    assignments = (
        ClassSubjectTeacher.objects
        .filter(school_class__school=school)
        .select_related(
            "school_class",
            "subject",
            "teacher__user"
        )
        .order_by(
            "school_class__name",
            "subject__name"
        )
    )

    return render(
        request,
        "school_admin/teachers/class_subject_teacher_list.html",
        {
            "school": school,
            "assignments": assignments,
        }
    )



@login_required
def class_subject_teacher_create(request, school_id):
    school = get_object_or_404(School, id=school_id)

    if request.method == "POST":
        form = ClassSubjectTeacherForm(request.POST, school=school)

        if form.is_valid():
            selected_classes = form.cleaned_data["school_classes"]
            selected_subjects = form.cleaned_data["subjects"]
            subject_teacher = form.cleaned_data.get("teacher")
            class_teacher = form.cleaned_data.get("class_teacher")

            created_count = 0
            updated_count = 0
            class_teacher_count = 0

            # -----------------------------------------
            # ASSIGN CLASS TEACHER
            # -----------------------------------------
            if class_teacher:
                for school_class in selected_classes:
                    school_class.class_teacher = class_teacher
                    school_class.save(update_fields=["class_teacher"])
                    class_teacher_count += 1

            # -----------------------------------------
            # ASSIGN SUBJECT TEACHER
            # -----------------------------------------
            if subject_teacher:
                for school_class in selected_classes:
                    for subject in selected_subjects:

                        assignment, created = (
                            ClassSubjectTeacher.objects.update_or_create(
                                school_class=school_class,
                                subject=subject,
                                defaults={
                                    "teacher": subject_teacher
                                }
                            )
                        )

                        if created:
                            created_count += 1
                        else:
                            updated_count += 1

            messages.success(
                request,
                (
                    f"Assignment saved successfully. "
                    f"{created_count} subject assignment(s) created, "
                    f"{updated_count} updated, "
                    f"{class_teacher_count} class teacher assignment(s) saved."
                )
            )

            return redirect(
                "school_admin:class_subject_teacher_list",
                school_id=school.id
            )

    else:
        form = ClassSubjectTeacherForm(school=school)

    return render(
        request,
        "school_admin/teachers/class_subject_teacher_form.html",
        {
            "school": school,
            "form": form,
            "title": "Assign Teachers",
        }
    )


@login_required
def class_subject_teacher_update(request, school_id, pk):
    school = get_object_or_404(School, id=school_id)
    assignment = get_object_or_404(ClassSubjectTeacher, pk=pk)

    if request.method == "POST":
        form = ClassSubjectTeacherForm(request.POST, instance=assignment, school=school)
        if form.is_valid():
            form.save()
            messages.success(request, "Assignment updated successfully.")
            return redirect("school_admin:class_subject_teacher_list", school_id=school.id)
    else:
        form = ClassSubjectTeacherForm(instance=assignment, school=school)

    return render(request, "school_admin/teachers/class_subject_teacher_form.html", {
        "school": school,
        "form": form,
        "title": "Edit Subject Teacher Assignment",
    })


@login_required
def class_subject_teacher_delete(request, school_id, pk):
    school = get_object_or_404(School, id=school_id)
    assignment = get_object_or_404(ClassSubjectTeacher, pk=pk)

    assignment.delete()
    messages.success(request, "Assignment deleted.")
    return redirect("school_admin:class_subject_teacher_list", school_id=school.id)




from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from django.contrib import messages

from finance.models import SchoolAccountant
from .forms import AccountantUserForm, SchoolAccountantForm



@portal_required("finance")
@login_required
def accountant_list(request, school_id):
    # Get the school
    school = get_object_or_404(School, id=school_id)

    # Filter only users with role 'accountant' in this school
    accountants = SchoolAccountant.objects.filter(school=school, user__role='accountant')

    return render(request, "school_admin/accountant/list.html", {
        "accountants": accountants,
        "school": school
    })


@login_required
def accountant_toggle_status(request, pk):
    # Get the SchoolAccountant object
    accountant = get_object_or_404(SchoolAccountant, pk=pk)

    # Toggle both the linked user's is_active and the accountant record
    user = accountant.user
    if user and user.role == "accountant":
        user.is_active = not user.is_active
        user.save()
        accountant.is_active = user.is_active
        accountant.save()
        messages.success(request, f"Accountant '{user.username}' status updated successfully.")
    else:
        messages.error(request, "Invalid accountant or role mismatch.")

    return redirect("school_admin:accountant_list", accountant.school.id)


@portal_required("finance")
@login_required
def accountant_create(request, school_id):
    school = get_object_or_404(School, id=school_id)

    if request.method == "POST":
        user_form = AccountantUserForm(request.POST)
        acc_form = SchoolAccountantForm(request.POST)

        if user_form.is_valid() and acc_form.is_valid():
            # Create User
            user = user_form.save(commit=False)
            user.set_password(user_form.cleaned_data["password1"])
            user.is_staff = user.role in ["accountant", "schooladmin", "teacher"]
            user.school = school  # <-- Assign school here
            user.save()

            # Create SchoolAccountant if role is accountant
            if user.role == "accountant":
                accountant = acc_form.save(commit=False)
                accountant.user = user
                accountant.school = school
                accountant.save()

            messages.success(request, "Accountant created successfully")
            return redirect("school_admin:accountant_list", school.id)
    else:
        user_form = AccountantUserForm()
        acc_form = SchoolAccountantForm()

    return render(request, "school_admin/accountant/form.html", {
        "user_form": user_form,
        "acc_form": acc_form,
        "school": school
    })



@login_required
def accountant_update(request, pk):
    accountant = get_object_or_404(SchoolAccountant, pk=pk)
    user = accountant.user
    school = accountant.school or user.school  # fallback to ensure school is set

    if request.method == "POST":
        user_form = AccountantUserForm(request.POST, instance=user)
        acc_form = SchoolAccountantForm(request.POST, instance=accountant)

        if user_form.is_valid() and acc_form.is_valid():
            # Update User
            user = user_form.save(commit=False)
            password = user_form.cleaned_data.get("password1")
            if password:
                user.set_password(password)

            # Assign school if missing
            if not getattr(user, "school", None):
                user.school = school

            # Set is_staff based on role
            user.is_staff = user.role in ["accountant", "schooladmin", "teacher"]
            user.save()

            # Handle SchoolAccountant
            if user.role == "accountant":
                accountant = acc_form.save(commit=False)
                accountant.user = user
                accountant.school = school  # ensure school is set
                accountant.save()
            else:
                # Role changed away from accountant → delete SchoolAccountant
                if accountant.pk:
                    accountant.delete()

            messages.success(request, "User updated successfully")
            return redirect(
                "school_admin:accountant_list",
                school.id
            )

    else:
        user_form = AccountantUserForm(instance=user)
        acc_form = SchoolAccountantForm(instance=accountant)

    return render(request, "school_admin/accountant/form.html", {
        "user_form": user_form,
        "acc_form": acc_form,
        "school": school
    })



from django.http import JsonResponse
from django.contrib import messages

@login_required
def school_term_settings(request):
    school = request.user.school

    # Default term_setting for display: pick latest or first
    term_setting = SchoolTermSetting.objects.filter(school=school).order_by("-id").first()

    # Handle AJAX request for dynamic next_term_begins
    if request.GET.get("ajax") == "1":
        session = request.GET.get("session")
        term = request.GET.get("term")
        ts = SchoolTermSetting.objects.filter(
            school=school,
            session=session,
            term=term
        ).first()
        return JsonResponse({
            "next_term_begins": ts.next_term_begins.isoformat() if ts and ts.next_term_begins else ""
        })

    # Handle form submission
    if request.method == "POST":
        session = request.POST.get("session")
        term = request.POST.get("term")
        next_term_begins = request.POST.get("next_term_begins")
        is_active = bool(request.POST.get("is_active"))

        # Update or create ensures one record per school/session/term
        term_setting, created = SchoolTermSetting.objects.update_or_create(
            school=school,
            session=session,
            term=term,
            defaults={
                # Preserve old date if input is empty
                "next_term_begins": next_term_begins or None,
                "is_active": is_active,
            }
        )

        messages.success(
            request,
            f"Term settings for {term_setting.session} Term {term_setting.term} saved successfully."
        )

        # Refresh term_setting to display updated values
        term_setting = SchoolTermSetting.objects.filter(
            school=school,
            session=session,
            term=term
        ).first()

    context = {
        "term_setting": term_setting,
        "sessions": [(s, s) for s in SESSION_LIST],  # tuple for template unpacking
    }
    return render(request, "school_admin/admin/school_term_setting.html", context)


@login_required
@user_passes_test(is_schooladmin)
def class_list(request, school_id):
    school = get_object_or_404(School, id=school_id)

    # Security check
    if request.user.school.id != school.id:
        return HttpResponse("Unauthorized", status=403)

    classes = SchoolClass.objects.filter(school=school)

    return render(request, "superadmin/classes/class_list.html", {
        "school": school,
        "classes": classes,
        "user_role": "School Admin"
    })

@login_required
@user_passes_test(is_schooladmin)
def subject_list(request, school_id):
    school = get_object_or_404(School, id=school_id)

    if request.user.school.id != school.id:
        return HttpResponse("Unauthorized", status=403)

    subjects = Subject.objects.filter(school=school)

    return render(request, "superadmin/subjects/subject_list.html", {
        "school": school,
        "subjects": subjects,
        "user_role": "School Admin"
    })   



from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.shortcuts import render

from students.models import MessageLog


@login_required
def whatsapp_delivery_status(request):

    if request.user.role != "schooladmin":
        raise PermissionDenied

    if not hasattr(request.user, "school_admin_profile"):
        raise PermissionDenied

    school = request.user.school_admin_profile.school

    logs = MessageLog.objects.filter(
        school=school,
        channel="whatsapp",
    ).select_related(
        "announcement"
    )

    # SEARCH
    search = request.GET.get("q", "").strip()

    if search:
        logs = logs.filter(
            Q(recipient__icontains=search)
            | Q(announcement__message__icontains=search)
        )

    # STATUS FILTER
    selected_status = request.GET.get("status", "").strip()

    valid_statuses = [
        "pending",
        "accepted",
        "sent",
        "delivered",
        "read",
        "failed",
    ]

    if selected_status in valid_statuses:
        logs = logs.filter(status=selected_status)

    # SUMMARY COUNTS FOR THE SCHOOL
    all_logs = MessageLog.objects.filter(
        school=school,
        channel="whatsapp",
    )

    summary = all_logs.aggregate(
        total=Count("id"),
        pending=Count("id", filter=Q(status="pending")),
        accepted=Count("id", filter=Q(status="accepted")),
        sent=Count("id", filter=Q(status="sent")),
        delivered=Count("id", filter=Q(status="delivered")),
        read=Count("id", filter=Q(status="read")),
        failed=Count("id", filter=Q(status="failed")),
    )

    # PAGINATION
    logs = logs.order_by(
        "-status_updated_at",
        "-sent_at",
        "-id",
    )

    paginator = Paginator(logs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "school": school,
        "logs": page_obj,
        "page_obj": page_obj,
        "summary": summary,
        "search": search,
        "selected_status": selected_status,
    }

    return render(
        request,
        "school_admin/whatsapp_delivery_status.html",
        context,
    )