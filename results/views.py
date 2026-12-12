from django.shortcuts import render, get_object_or_404
from .models import Student, Score, Psychomotor, Affective, School, Subject, ClassSubjectTeacher
import random
import qrcode
from io import BytesIO
from .utils import portal_required, save_qr_to_student, generate_verification_qr
from django.templatetags.static import static
from finance.models import SchoolTermSetting
from finance.utils import get_next_term_begins
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.template.loader import get_template
from xhtml2pdf import pisa

from students.models import Student
from results.models import Score




# Result portal for a student

def student_result(request, student_id):
    student = get_object_or_404(Student, id=student_id)
    scores = Score.objects.filter(student=student)
    total_marks = sum([s.total for s in scores])
    average_score = total_marks / scores.count() if scores.exists() else 0
    best_subject = max(scores, key=lambda x: x.total).subject.name if scores.exists() else None
    least_subject = min(scores, key=lambda x: x.total).subject.name if scores.exists() else None

    # Random comments
    principal_comments = [
        f"{student.user.first_name}, keep up the great work!",
        f"{student.user.first_name}, strive for excellence in all subjects.",
        f"{student.user.first_name}, well done this term!"
    ]
    teacher_comments = [
        f"{student.user.first_name}, you have improved a lot this term.",
        f"{student.user.first_name}, keep focusing on your weak areas.",
        f"{student.user.first_name}, excellent effort in class."
    ]

    # QR Code generation
    qr = qrcode.QRCode(box_size=2, border=2)
    qr.add_data(f"Student ID: {student.id} - Total: {total_marks}")
    qr.make(fit=True)
    img = qr.make_image()
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    qr_code_base64 = base64.b64encode(buffer.getvalue()).decode()

    context = {
        'student': student,
        'scores': scores,
        'total_marks': total_marks,
        'average_score': round(average_score,2),
        'best_subject': best_subject,
        'least_subject': least_subject,
        'principal_comment': random.choice(principal_comments),
        'teacher_comment': random.choice(teacher_comments),
        'qr_code': qr_code_base64,
    }
    return render(request, 'results/student_result.html', context)

def student_result(request, student_id):
    student = get_object_or_404(Student, id=student_id)
    scores = Score.objects.filter(student=student)
    total_marks = sum([s.total for s in scores])
    average_score = total_marks / scores.count() if scores.exists() else 0

    # Determine overall grade
    if average_score >= 70:
        overall_grade = 'A'
    elif average_score >= 60:
        overall_grade = 'B'
    elif average_score >= 50:
        overall_grade = 'C'
    elif average_score >= 45:
        overall_grade = 'D'
    else:
        overall_grade = 'F'

    best_subject = max(scores, key=lambda x: x.total).subject.name if scores.exists() else None
    least_subject = min(scores, key=lambda x: x.total).subject.name if scores.exists() else None

    # Comments based on grade
    principal_comments_dict = {
        'A': [f"{student.user.first_name}, excellent performance! Keep it up!",
              f"{student.user.first_name}, outstanding achievement this term!"],
        'B': [f"{student.user.first_name}, good job! Aim higher next term.",
              f"{student.user.first_name}, solid effort! Maintain consistency."],
        'C': [f"{student.user.first_name}, satisfactory performance, more effort is needed.",
              f"{student.user.first_name}, focus on weak subjects next term."],
        'D': [f"{student.user.first_name}, needs improvement. Let’s work harder!",
              f"{student.user.first_name}, concentrate and improve performance."],
        'F': [f"{student.user.first_name}, poor performance. Immediate improvement required!",
              f"{student.user.first_name}, please seek help and work harder!"]
    }

    teacher_comments_dict = {
        'A': [f"{student.user.first_name}, excellent class participation and results.",
              f"{student.user.first_name}, a role model in class."],
        'B': [f"{student.user.first_name}, good effort, can still improve.",
              f"{student.user.first_name}, focus on challenging topics."],
        'C': [f"{student.user.first_name}, needs to put in more effort.",
              f"{student.user.first_name}, practice consistently to improve."],
        'D': [f"{student.user.first_name}, slow progress, extra support needed.",
              f"{student.user.first_name}, must improve dedication."],
        'F': [f"{student.user.first_name}, poor engagement. Immediate attention required.",
              f"{student.user.first_name}, remedial support recommended."]
    }

    import random
    principal_comment = random.choice(principal_comments_dict[overall_grade])
    teacher_comment = random.choice(teacher_comments_dict[overall_grade])

    # QR Code generation
    import qrcode
    from io import BytesIO
    import base64
    qr = qrcode.QRCode(box_size=2, border=2)
    qr.add_data(f"Student ID: {student.id} - Total: {total_marks}")
    qr.make(fit=True)
    img = qr.make_image()
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    qr_code_base64 = base64.b64encode(buffer.getvalue()).decode()

    context = {
        'student': student,
        'scores': scores,
        'total_marks': total_marks,
        'average_score': round(average_score,2),
        'best_subject': best_subject,
        'least_subject': least_subject,
        'principal_comment': principal_comment,
        'teacher_comment': teacher_comment,
        'qr_code': qr_code_base64,
    }
    return render(request, 'results/student_result.html', context)




from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from django.contrib.auth.decorators import login_required
from .utils import SESSION_LIST  # import the session list

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from django.contrib.auth.decorators import login_required, user_passes_test
from django.apps import apps

Score = apps.get_model('results', 'Score')
Student = apps.get_model('students', 'Student')
SchoolClass = apps.get_model('students', 'SchoolClass')
School = apps.get_model('accounts', 'School')
try:
    Subject = apps.get_model('results', 'Subject')
except LookupError:
    Subject = None

from accounts.models import SystemSetting
from .models import ClassScoreSetting
from .utils import SESSION_LIST


def is_admin(user):
    return hasattr(user, "admin_profile")

def is_teacher(user):
    return hasattr(user, "teacher_profile")


@login_required
def bulk_score_entry(request, school_id):
    
    user = request.user
    teacher = getattr(user, 'teacher_profile', None)
    admin = getattr(user, 'admin_profile', None)

    school = get_object_or_404(School, id=school_id)


# override if dropdown is used (admin selects another school)
    selected_school_id = request.GET.get('school_id')
    selected_school = school  # default
    if selected_school_id:
        try:
            selected_school = School.objects.get(id=int(selected_school_id))
        except School.DoesNotExist:
            selected_school = school

    classes_qs = SchoolClass.objects.filter(school=selected_school).order_by('name')

    selected_class_id = request.GET.get('class_id') or request.POST.get('class_id')
    selected_class = None
    if selected_class_id:
        try:
            selected_class = classes_qs.get(id=int(selected_class_id))
        except SchoolClass.DoesNotExist:
            selected_class = None

# if only one class, select it automatically
    if not selected_class and classes_qs.count() == 1:
        selected_class = classes_qs.first()        

    # Get current session and term
    setting = SystemSetting.objects.first()
    current_session = setting.current_session if setting else SESSION_LIST[0]
    current_term = setting.current_term if setting else "1"

    selected_session = request.GET.get("session") or request.POST.get("session") or current_session
    selected_term = request.GET.get("term") or request.POST.get("term") or current_term

    # --- CLASSES ---
    classes = SchoolClass.objects.filter(school=selected_school)
    students = Student.objects.filter(school_class__in=classes)
    # --- CLASSES ---
    if admin:
        classes_qs = SchoolClass.objects.filter(school=selected_school).order_by('name')
    elif teacher:
    # Classes where this teacher teaches any subject
        classes_qs = SchoolClass.objects.filter(subject_teachers__teacher=teacher).distinct().order_by('name')
    else:
        classes_qs = SchoolClass.objects.filter(school=selected_school).order_by('name')

# --- SELECT CLASS ---
    selected_class_id = request.GET.get('class_id') or request.POST.get('class_id')
    selected_class = None
    if selected_class_id:
        try:
            selected_class = classes_qs.get(id=int(selected_class_id))
        except SchoolClass.DoesNotExist:
            selected_class = None
    if not selected_class and classes_qs.count() == 1:
        selected_class = classes_qs.first()

# --- SUBJECTS ---
    if admin:
        subjects_qs = Subject.objects.filter(school=selected_school)
    elif teacher:
        if selected_class:
            # Subjects in this class that this teacher teaches
            subjects_qs = Subject.objects.filter(
                class_teachers__teacher=teacher,
                class_teachers__school_class=selected_class
            ).distinct()
        else:
            # All subjects this teacher teaches in the school
            subjects_qs = Subject.objects.filter(
                class_teachers__teacher=teacher,
                class_teachers__school_class__school=selected_school
            ).distinct()
    else:
        subjects_qs = Subject.objects.filter(school=selected_school)

    selected_subject_ids = request.GET.getlist('subject_id') or request.POST.getlist('subject_id')
    selected_subject_ids = [int(sid) for sid in selected_subject_ids]
    selected_subjects = Subject.objects.filter(id__in=selected_subject_ids) if selected_subject_ids else []

    # --- STUDENTS ---
    students_qs = Student.objects.filter(school_class=selected_class).order_by('user__first_name', 'user__last_name')
    page = request.GET.get('page') or request.POST.get('page') or 1
    paginator = Paginator(students_qs, 20)
    try:
        students_page = paginator.page(page)
    except PageNotAnInteger:
        students_page = paginator.page(1)
    except EmptyPage:
        students_page = paginator.page(paginator.num_pages)

    page_students = list(students_page.object_list)
    page_student_ids = [s.id for s in page_students]

    # --- ENSURE SCORES EXIST ---
   
    # --- GET SCORES ---
    scores = Score.objects.filter(
        student__id__in=page_student_ids,
        subject__id__in=selected_subject_ids,
        session=selected_session,
        term=selected_term,
        school=selected_school,
    )
    scores_map = {}
    for sc in scores:
        scores_map.setdefault(sc.student_id, {})[sc.subject_id] = sc

    # --- CLASS SCORE SETTINGS ---
    is_ca_enabled = True
    ca_max = 40
    exam_max = 60
    mode = 'ca_exam'
    if selected_class:
        try:
            setting = selected_class.score_setting
            is_ca_enabled = setting.uses_ca
            ca_max = setting.ca_max
            exam_max = setting.exam_max
            mode = 'exam_only' if not is_ca_enabled else 'ca_exam'
        except ClassScoreSetting.DoesNotExist:
            pass

    # --- POST: SAVE SCORES ---
    if request.method == 'POST' and 'delete_student' not in request.POST:
        errors = []
        for st in page_students:
            for sid in selected_subject_ids:
                exam_val_str = request.POST.get(f"exam_{st.id}_{sid}", "").strip()
                ca_val_str = request.POST.get(f"ca_{st.id}_{sid}", "").strip() if is_ca_enabled else ""

        # ✅ STEP 3A: Skip if BOTH are empty
                if exam_val_str == "" and ca_val_str == "":
                    continue

        # ✅ STEP 3B: Convert values
                exam_val = float(exam_val_str) if exam_val_str else 0
                ca_val = float(ca_val_str) if ca_val_str else 0

        # ✅ STEP 3C: Validate
                if not (0 <= exam_val <= exam_max):
                    errors.append(f"Exam must be 0–{exam_max} for {st.full_name()}")
                    continue

                if is_ca_enabled and not (0 <= ca_val <= ca_max):
                    errors.append(f"CA must be 0–{ca_max} for {st.full_name()}")
                    continue

        # ✅ STEP 3D: Get subject
                subj = Subject.objects.filter(id=sid).first()
                if not subj:
                    continue

        # ✅ STEP 3E: Save ONLY if data exists
                score_obj, created = Score.objects.get_or_create(
                    student=st,
                    subject=subj,
                    session=selected_session,
                    term=selected_term,
                    school=selected_school,
                    school_class=selected_class,
                    defaults={'ca': ca_val, 'exam': exam_val}
                )

                if not created:
                    score_obj.ca = ca_val
                    score_obj.exam = exam_val
                    score_obj.save()

        if errors:
            for err in errors:
                messages.error(request, err)
        else:
            messages.success(request, "Scores saved successfully.")

        # Redirect with query params
        params = [f'class_id={selected_class.id}']
        for sid in selected_subject_ids:
            params.append(f'subject_id={sid}')
        params.append(f'term={selected_term}')
        params.append(f'session={selected_session}')
        params.append(f'page={students_page.number}')
        return redirect(f"{request.path}?{'&'.join(params)}")

    return render(request, 'results/bulk_score_entry.html', {
        'school': selected_school,
        'classes': classes_qs,
        'subjects': subjects_qs,
        'selected_class': selected_class,
        'selected_subject_ids': selected_subject_ids,
        'selected_subjects': selected_subjects,
        'students_page': students_page,
        'scores_map': scores_map,
        'paginator': paginator,
        'page_obj': students_page,
        'selected_term': selected_term,
        'term_choices': {'1': 'Term 1', '2': 'Term 2', '3': 'Term 3'},
        'selected_session': selected_session,
        'session_choices': SESSION_LIST,
        'is_ca_enabled': is_ca_enabled,
        'ca_max': ca_max,
        'exam_max': exam_max,
        'mode': mode,
        'is_admin': admin is not None,
        'is_teacher': teacher is not None,
    })








from .models import ClassScoreSetting

@login_required
def class_score_settings(request, school_id):
    school = get_object_or_404(School, id=school_id)

    # Keep ordering and eager loading
    classes = (
        SchoolClass.objects
        .filter(school=school)
        .order_by("name")
        .select_related("score_setting")
    )

    if request.method == "POST":
        for cls in classes:
            # Ensure a settings object exists
            setting, _ = ClassScoreSetting.objects.get_or_create(
                school_class=cls
            )

            # Allow zero values
            ca_max = request.POST.get(f"ca_max_{cls.id}", "0")
            exam_max = request.POST.get(f"exam_max_{cls.id}", "0")

            # Position toggle
            show_position = f"show_position_{cls.id}" in request.POST

            # Safely convert values
            try:
                setting.ca_max = max(0, int(float(ca_max)))
            except (ValueError, TypeError):
                setting.ca_max = 0

            try:
                setting.exam_max = max(0, int(float(exam_max)))
            except (ValueError, TypeError):
                setting.exam_max = 0

            # ✅ Save toggle
            setting.show_position = show_position

            # Save everything once
            setting.save()

        messages.success(request, "Score settings updated successfully.")
        return redirect(request.path)

    class_score_settings = (
        ClassScoreSetting.objects
        .filter(school_class__school=school)
        .select_related("school_class")
    )

    return render(
        request,
        "results/class_score_settings.html",
        {
            "school": school,
            "classes": classes,
            "class_score_settings": class_score_settings,
        },
    )






from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect
from .models import Score

@csrf_protect
@require_POST
def delete_score(request, student_id, subject_id):
    try:
        deleted, _ = Score.objects.filter(student_id=student_id, subject_id=subject_id).delete()
        if deleted:
            return JsonResponse({'status': 'success'})
        return JsonResponse({'status': 'error', 'message': 'Score not found'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)







from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.forms import modelformset_factory
from django.apps import apps
from django.contrib.auth.decorators import login_required

Psychomotor = apps.get_model('results', 'Psychomotor')
Affective = apps.get_model('results', 'Affective')
Student = apps.get_model('students', 'Student')
SchoolClass = apps.get_model('students', 'SchoolClass')
School = apps.get_model('accounts', 'School')

from .forms import PsychomotorForm, AffectiveForm
from accounts.models import SystemSetting
from .utils import SESSION_LIST


@login_required
def bulk_psycho_affective(request, school_id):

    # ----------------------------
    # SAFE SESSION/TERM HANDLING
    # ----------------------------
    setting = SystemSetting.objects.first()
    if setting:
        current_session = setting.current_session
        current_term = setting.current_term
    else:
        current_session = "2024/2025"
        current_term = "1"

    # ----------------------------
    # SESSION + TERM CAPTURE
    # ----------------------------
    session_choices = SESSION_LIST
    selected_session = (
        request.GET.get("session")
        or request.POST.get("session")
        or current_session
    )

    term_choices = {
        "1": "Term 1",
        "2": "Term 2",
        "3": "Term 3",
    }
    selected_term = (
        request.GET.get("term")
        or request.POST.get("term")
        or current_term
    )

    # ----------------------------
    # USER / SCHOOL CONTEXT
    # ----------------------------
    teacher = getattr(request.user, 'teacher_profile', None)
    admin = getattr(request.user, 'admin_profile', None)
    school = get_object_or_404(School, id=school_id)

# Allow admin/superadmin to switch school from dropdown
    selected_school_id = request.GET.get("school_id")
    selected_school = school

    if selected_school_id:
        try:
            selected_school = School.objects.get(id=int(selected_school_id))
        except School.DoesNotExist:
            selected_school = school

    # ----------------------------
    # CLASSES AVAILABLE TO TEACHER
    # ----------------------------
    if admin:
        classes_qs = SchoolClass.objects.filter(school=selected_school).order_by("name")

    elif teacher:
        classes_qs = SchoolClass.objects.filter(
            Q(teachers=teacher) |
            Q(subject_teachers__teacher=teacher) |
            Q(class_teacher=teacher)
        ).distinct().order_by("name")

    else:  # superadmin
        classes_qs = SchoolClass.objects.filter(school=selected_school).order_by("name")

    selected_class_id = request.GET.get('class_id') or request.POST.get('class_id')
    page_num = request.GET.get('page') or request.POST.get('page') or 1

    selected_class = None

    if selected_class_id:
        try:
            selected_class = classes_qs.get(id=int(selected_class_id))
        except (ValueError, TypeError, SchoolClass.DoesNotExist):
            selected_class = None

    # Automatically select the first available class
    if not selected_class:
        selected_class = classes_qs.first()

    # Display an empty state when no classes exist
    if not selected_class:
        messages.warning(
            request,
            "No classes are currently available for this school. "
            "Please create a class or contact your school administrator."
        )

        return render(request, 'results/bulk_psycho_affective.html', {
            'school': selected_school,
            'selected_school': selected_school,
            'classes': classes_qs,
            'selected_class': None,
            'students_page': None,
            'rows': [],
            'paginator': None,
            'page_obj': None,
            'session_choices': session_choices,
            'selected_session': selected_session,
            'term_choices': term_choices,
            'selected_term': selected_term,
            'no_classes_available': True,
        })

    # ----------------------------
    # STUDENTS IN CLASS + PAGINATION
    # ----------------------------
    students_qs = Student.objects.filter(
        school_class=selected_class
    ).order_by('user__first_name', 'user__last_name')

    paginator = Paginator(students_qs, 20)

    try:
        students_page = paginator.page(page_num)
    except PageNotAnInteger:
        students_page = paginator.page(1)
    except EmptyPage:
        students_page = paginator.page(paginator.num_pages)

    page_students = list(students_page.object_list)

    # ----------------------------
    # ENSURE PSYCHOMOTOR + AFFECTIVE EXIST
    # ----------------------------
    for st in page_students:
        Psychomotor.objects.get_or_create(
            student=st,
            session=selected_session,
            term=selected_term,
            defaults={
                'neatness': 1,
                'agility': 1,
                'creativity': 1,
                'sports': 1,
                'handwriting': 1,
                'school': selected_school,
            }
        )

        Affective.objects.get_or_create(
            student=st,
            session=selected_session,
            term=selected_term,
            defaults={
                'punctuality': 1,
                'cooperation': 1,
                'behavior': 1,
                'attentiveness': 1,
                'perseverance': 1,
                'school': selected_school,
            }
        )

    # ----------------------------
    # PRELOAD INSTANCES FOR DISPLAY
    # ----------------------------
    psy_instances = [
        Psychomotor.objects.filter(
            student=st, session=selected_session, term=selected_term,school=selected_school
        ).first()
        for st in page_students
    ]

    aff_instances = [
        Affective.objects.filter(
            student=st, session=selected_session, term=selected_term,school=selected_school
        ).first()
        for st in page_students
    ]

    # ----------------------------
    # BUILD FORM ROWS
    # ----------------------------
    rows = []
    for idx, student in enumerate(page_students):
        psy_inst = psy_instances[idx]
        aff_inst = aff_instances[idx]

        psy_prefix = f'psy-{idx}'
        aff_prefix = f'aff-{idx}'

        if request.method == 'POST':
            psy_form = PsychomotorForm(request.POST, prefix=psy_prefix, instance=psy_inst)
            aff_form = AffectiveForm(request.POST, prefix=aff_prefix, instance=aff_inst)
        else:
            psy_form = PsychomotorForm(prefix=psy_prefix, instance=psy_inst)
            aff_form = AffectiveForm(prefix=aff_prefix, instance=aff_inst)

        rows.append({
            'student': student,
            'psy_form': psy_form,
            'aff_form': aff_form,
            'psy_prefix': psy_prefix,
            'aff_prefix': aff_prefix,
            'index': idx
        })

    # ----------------------------
    # POST HANDLING
    # ----------------------------
    if request.method == 'POST':
        all_valid = all(r['psy_form'].is_valid() and r['aff_form'].is_valid() for r in rows)

        if all_valid:
            for r in rows:
                psy_obj = r['psy_form'].save(commit=False)
                aff_obj = r['aff_form'].save(commit=False)

                psy_obj.school = selected_school
                aff_obj.school = selected_school

                psy_obj.recorded_by = request.user
                aff_obj.recorded_by = request.user

                psy_obj.save()
                aff_obj.save()

            messages.success(request, "Progress saved successfully. You may continue later.")

            params = [
                f'class_id={selected_class.id}',
                f'page={students_page.number}',
                f'term={selected_term}',
                f'session={selected_session}',
            ]
            return redirect(f"{request.path}?{'&'.join(params)}")

        else:
            messages.error(request, "There were validation errors. Please correct and save again.")
    

    schools = School.objects.all()
    # ----------------------------
    # RENDER PAGE
    # ----------------------------
    context = {
        'school': selected_school,
        'selected_school': selected_school,
        'classes': classes_qs,
        'selected_class': selected_class,
        'students_page': students_page,
        'rows': rows,
        'paginator': paginator,
        'page_obj': students_page,

        'session_choices': session_choices,
        'selected_session': selected_session,

        'term_choices': term_choices,
        'selected_term': selected_term,
    }

    return render(request, 'results/bulk_psycho_affective.html', context)








from django.http import HttpResponse
from .utils import render_to_pdf


def generate_termly_report(request, student_id):
    student = get_object_or_404(Student, id=student_id)
    scores = Score.objects.filter(student=student)
    psycho = Psychomotor.objects.get(student=student)
    affective = Affective.objects.get(student=student)
    total_marks = sum([s.total for s in scores])
    average_score = total_marks / scores.count() if scores.exists() else 0

    # Overall grade
    if average_score >= 70: grade = 'A'
    elif average_score >= 60: grade = 'B'
    elif average_score >= 50: grade = 'C'
    elif average_score >= 45: grade = 'D'
    else: grade = 'F'

    # Comments based on grade
    import random
    principal_comments_dict = {
        'A': [f"{student.user.first_name}, excellent performance! Keep it up!"],
        'B': [f"{student.user.first_name}, good job! Aim higher next term."],
        'C': [f"{student.user.first_name}, satisfactory performance, more effort is needed."],
        'D': [f"{student.user.first_name}, needs improvement. Let's work harder!"],
        'F': [f"{student.user.first_name}, poor performance. Immediate improvement required!"]
    }
    teacher_comments_dict = {
        'A': [f"{student.user.first_name}, excellent class participation and results."],
        'B': [f"{student.user.first_name}, good effort, can still improve."],
        'C': [f"{student.user.first_name}, needs to put in more effort."],
        'D': [f"{student.user.first_name}, slow progress, extra support needed."],
        'F': [f"{student.user.first_name}, poor engagement. Immediate attention required."]
    }

    # QR Code generation
    import qrcode
    import base64
    from io import BytesIO
    qr = qrcode.QRCode(box_size=2, border=2)
    qr.add_data(f"Student ID: {student.id} - Total: {total_marks}")
    qr.make(fit=True)
    img = qr.make_image()
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    qr_code_base64 = base64.b64encode(buffer.getvalue()).decode()

    context = {
        'student': student,
        'scores': scores,
        'total_marks': total_marks,
        'average_score': round(average_score,2),
        'best_subject': max(scores, key=lambda x: x.total).subject.name if scores.exists() else None,
        'least_subject': min(scores, key=lambda x: x.total).subject.name if scores.exists() else None,
        'principal_comment': random.choice(principal_comments_dict[grade]),
        'teacher_comment': random.choice(teacher_comments_dict[grade]),
        'psycho': psycho,
        'affective': affective,
        'qr_code': qr_code_base64
    }

    pdf = render_to_pdf('results/termly_report.html', context)
    if pdf:
        response = HttpResponse(pdf, content_type='application/pdf')
        filename = f"{student.user.get_full_name()}_Termly_Report.pdf"
        content = f"inline; filename={filename}"
        response['Content-Disposition'] = content
        return response
    return HttpResponse("Error generating PDF")


import pandas as pd
from django.shortcuts import render, redirect
from .models import Student, Score, Subject
from accounts.models import School
from django.contrib import messages
from django.contrib.auth.models import User

# Bulk Student Upload

def bulk_student_upload(request, school_id):
    school = School.objects.get(id=school_id)
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        df = pd.read_csv(file)
        for _, row in df.iterrows():
            user, created = User.objects.get_or_create(username=row['username'], defaults={
                'first_name': row['first_name'],
                'last_name': row['last_name'],
                'email': row.get('email', '')
            })
            Student.objects.get_or_create(
                user=user,
                school=school,
                gender=row['gender'],
                student_class=row['student_class']
            )
        messages.success(request, "Students uploaded successfully")
        return redirect('school_dashboard', school_id=school.id)
    return render(request, 'results/bulk_student_upload.html', {'school': school})

# Bulk Score Upload

def bulk_score_upload(request, school_id):
    school = School.objects.get(id=school_id)
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        df = pd.read_csv(file)
        for _, row in df.iterrows():
            student = Student.objects.get(user__username=row['username'], school=school)
            subject, _ = Subject.objects.get_or_create(name=row['subject'], school=school)
            Score.objects.update_or_create(
                student=student,
                subject=subject,
                defaults={'ca_score': row['ca_score'], 'exam_score': row['exam_score']}
            )
        messages.success(request, "Scores uploaded successfully")
        return redirect('school_dashboard', school_id=school.id)
    return render(request, 'results/bulk_score_upload.html', {'school': school})



def generate_cumulative_report(request, student_id):
    student = Student.objects.get(id=student_id)
    scores = Score.objects.filter(student=student)
    
    # Aggregate by subject across all terms
    cumulative_scores = {}
    for s in scores:
        if s.subject.name not in cumulative_scores:
            cumulative_scores[s.subject.name] = {'ca':0, 'exam':0, 'count':0, 'teacher': s.subject.teacher.user.get_full_name()}
        cumulative_scores[s.subject.name]['ca'] += s.ca_score
        cumulative_scores[s.subject.name]['exam'] += s.exam_score
        cumulative_scores[s.subject.name]['count'] += 1

    # Compute average per subject
    final_scores = []
    total_marks = 0
    for subject, vals in cumulative_scores.items():
        ca_avg = vals['ca']/vals['count']
        exam_avg = vals['exam']/vals['count']
        total = ca_avg + exam_avg
        grade = 'A' if total>=70 else 'B' if total>=60 else 'C' if total>=50 else 'D' if total>=45 else 'F'
        total_marks += total
        final_scores.append({'subject': subject, 'ca': ca_avg, 'exam': exam_avg, 'total': total, 'grade': grade, 'teacher': vals['teacher']})

    average_score = total_marks / len(final_scores) if final_scores else 0

    # Use the same comment logic based on cumulative average
    import random
    if average_score >= 70: grade = 'A'
    elif average_score >= 60: grade = 'B'
    elif average_score >= 50: grade = 'C'
    elif average_score >= 45: grade = 'D'
    else: grade = 'F'

    principal_comments = {
        'A': [f"{student.user.first_name}, exceptional cumulative performance!"],
        'B': [f"{student.user.first_name}, good overall achievement."],
        'C': [f"{student.user.first_name}, satisfactory cumulative results."],
        'D': [f"{student.user.first_name}, needs improvement in several subjects."],
        'F': [f"{student.user.first_name}, poor overall performance."]
    }
    teacher_comments = {
        'A': [f"{student.user.first_name}, excellent class participation."],
        'B': [f"{student.user.first_name}, solid overall effort."],
        'C': [f"{student.user.first_name}, more effort required."],
        'D': [f"{student.user.first_name}, improvement needed."],
        'F': [f"{student.user.first_name}, must work harder."]
    }

    context = {
        'student': student,
        'scores': final_scores,
        'total_marks': total_marks,
        'average_score': round(average_score,2),
        'principal_comment': random.choice(principal_comments[grade]),
        'teacher_comment': random.choice(teacher_comments[grade])
    }

    from .utils import render_to_pdf
    pdf = render_to_pdf('results/termly_report.html', context)
    if pdf:
        response = HttpResponse(pdf, content_type='application/pdf')
        filename = f"{student.user.get_full_name()}_Cumulative_Report.pdf"
        response['Content-Disposition'] = f"inline; filename={filename}"
        return response
    return HttpResponse("Error generating cumulative PDF")



from django.contrib.auth.decorators import login_required
from accounts.models import Teacher, School
from results.models import Student


@login_required
def teacher_dashboard(request):
    teacher = Teacher.objects.get(user=request.user)
    school = teacher.school
    students = Student.objects.filter(school=school)
    return render(request, 'results/teacher_dashboard.html', {
        'teacher': teacher,
        'school': school,
        'students': students
    })


from django.shortcuts import get_object_or_404
from django.http import HttpResponse
from .utils import render_to_pdf
from results.models import Student, Score, Psychomotor, Affective
import random
import qrcode
import base64
from io import BytesIO


def student_report_pdf(request, student_id):
    student = get_object_or_404(Student, id=student_id)
    scores = Score.objects.filter(student=student)
    psycho = Psychomotor.objects.get(student=student)
    affective = Affective.objects.get(student=student)

    total_marks = sum([s.total for s in scores])
    average_score = total_marks / scores.count() if scores.exists() else 0

    best_subject = max(scores, key=lambda x: x.total).subject.name if scores.exists() else None
    least_subject = min(scores, key=lambda x: x.total).subject.name if scores.exists() else None

    # Grade for comment selection
    if average_score >= 70: grade = 'A'
    elif average_score >= 60: grade = 'B'
    elif average_score >= 50: grade = 'C'
    elif average_score >= 45: grade = 'D'
    else: grade = 'F'

    # Randomized comments
    principal_comments = {
        'A': [f"{student.user.first_name}, excellent performance! Keep it up!"],
        'B': [f"{student.user.first_name}, good job! Aim higher next term."],
        'C': [f"{student.user.first_name}, satisfactory performance, more effort is needed."],
        'D': [f"{student.user.first_name}, needs improvement. Let's work harder!"],
        'F': [f"{student.user.first_name}, poor performance. Immediate improvement required!"]
    }
    teacher_comments = {
        'A': [f"{student.user.first_name}, excellent class participation and results."],
        'B': [f"{student.user.first_name}, good effort, can still improve."],
        'C': [f"{student.user.first_name}, needs to put in more effort."],
        'D': [f"{student.user.first_name}, slow progress, extra support needed."],
        'F': [f"{student.user.first_name}, poor engagement. Immediate attention required."]
    }

    # Generate QR code
    qr = qrcode.QRCode(box_size=2, border=2)
    qr.add_data(f"Student ID: {student.id} - Total: {total_marks}")
    qr.make(fit=True)
    img = qr.make_image()
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    qr_code_base64 = base64.b64encode(buffer.getvalue()).decode()

    context = {
        'student': student,
        'scores': scores,
        'total_marks': total_marks,
        'average_score': round(average_score,2),
        'best_subject': best_subject,
        'least_subject': least_subject,
        'psycho': psycho,
        'affective': affective,
        'principal_comment': random.choice(principal_comments[grade]),
        'teacher_comment': random.choice(teacher_comments[grade]),
        'qr_code': qr_code_base64
    }

    pdf = render_to_pdf('results/student_report.html', context)
    if pdf:
        response = HttpResponse(pdf, content_type='application/pdf')
        filename = f"{student.user.get_full_name()}_Report.pdf"
        response['Content-Disposition'] = f"inline; filename={filename}"
        return response
    return HttpResponse("Error generating PDF")



import csv
from django.http import HttpResponse



def download_students_template(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename=students_template.csv'
    writer = csv.writer(response)
    writer.writerow(['username','first_name','last_name','gender','student_class','email'])
    return response

@portal_required("results")
def download_scores_template(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename=scores_template.csv'
    writer = csv.writer(response)
    writer.writerow(['username','subject','ca_score','exam_score','term'])
    return response


from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse
from django.contrib import messages
from django.core.paginator import Paginator
from django.template.loader import render_to_string
from django.contrib.auth.decorators import login_required
from django.apps import apps
import datetime
import io
from .utils import SESSION_LIST
# PDF helper
from xhtml2pdf import pisa

# Excel
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

# Models (get dynamically - adjust app_label if models are elsewhere)
Score = apps.get_model('results', 'Score') if apps.is_installed('results') else None
Psychomotor = apps.get_model('results', 'Psychomotor')
Affective = apps.get_model('results', 'Affective')
Student = apps.get_model('students', 'Student') if apps.is_installed('students') else apps.get_model('results', 'Student')
School = apps.get_model('accounts', 'School')
SchoolClass = apps.get_model('students', 'SchoolClass')
Teacher = apps.get_model('staff', 'Teacher') if apps.is_installed('staff') else None
Subject = None
try:
    Subject = apps.get_model('results', 'Subject')
except Exception:
    Subject = None

# Helpers
def render_to_pdf(template_src, context_dict={}):
    html = render_to_string(template_src, context_dict)
    result = io.BytesIO()
    pdf = pisa.pisaDocument(io.BytesIO(html.encode("UTF-8")), result)
    if not pdf.err:
        return HttpResponse(result.getvalue(), content_type='application/pdf')
    return None


# Define term choices


@login_required
def results_dashboard(request, school_id):
    user = request.user
    school = get_object_or_404(School, id=school_id)

    teacher = getattr(user, 'teacher_profile', None)
    is_admin = user.is_staff or user.is_superuser

    # Filters
    class_id = request.GET.get('class_id') or ''
    subject_id = request.GET.get('subject_id') or ''
    term = request.GET.get('term') or ''
    session = request.GET.get('session') or ''
    student_q = request.GET.get('student') or ''

    # Classes
    if teacher and not is_admin:
        classes_qs = SchoolClass.objects.filter(teachers=teacher, school=school)
    else:
        classes_qs = SchoolClass.objects.filter(school=school)

    # Students
    students = Student.objects.filter(user__is_active=True, school_class__school=school)
    if not is_admin and teacher:
        teacher_class_ids = [c.id for c in classes_qs]
        students = students.filter(school_class__id__in=teacher_class_ids)
    if class_id:
        students = students.filter(school_class_id=class_id)
    if student_q:
        students = (
            students.filter(user__first_name__icontains=student_q) |
            students.filter(user__last_name__icontains=student_q) |
            students.filter(admission_no__icontains=student_q)
        )

    students = students.order_by('user__first_name', 'user__last_name')

    # Pagination
    page = request.GET.get('page', 1)
    paginator = Paginator(students, 20)
    try:
        students_page = paginator.page(page)
    except:
        students_page = paginator.page(1)

    student_ids = [s.id for s in students_page.object_list]

    # Subjects assigned to teacher via ClassSubjectTeacher
    if teacher and not is_admin:
        cst_qs = ClassSubjectTeacher.objects.filter(
            teacher=teacher,
            school_class__in=students_page.object_list.values_list('school_class', flat=True)
        )
        subjects_qs = Subject.objects.filter(
            id__in=cst_qs.values_list('subject_id', flat=True)
        )
    else:
        subjects_qs = Subject.objects.filter(school=school)

    # Scores filtered by teacher's subjects
    score_filters = {'student__id__in': student_ids}
    if subject_id:
        score_filters['subject_id'] = subject_id
    if term:
        score_filters['term'] = term
    if session:
        score_filters['session'] = session

    if teacher and not is_admin:
        score_qs = Score.objects.filter(**score_filters, subject__in=subjects_qs)
    else:
        score_qs = Score.objects.filter(**score_filters)

    # Psychomotor / Affective
    psy_qs = Psychomotor.objects.filter(student__id__in=student_ids)
    aff_qs = Affective.objects.filter(student__id__in=student_ids)

    # Lookup maps
    scores_map = {}
    for sc in score_qs:
        scores_map.setdefault(sc.student_id, []).append(sc)
    psy_map = {p.student_id: p for p in psy_qs}
    aff_map = {a.student_id: a for a in aff_qs}

    # Subject → teacher map
    subj_teacher_map = {}
    for cst in ClassSubjectTeacher.objects.filter(
        subject__in=subjects_qs, school_class__in=students_page.object_list.values_list('school_class', flat=True)
    ):
        subj_teacher_map[cst.subject_id] = cst.teacher.user.get_full_name() if cst.teacher else ''

    # Build rows
    rows = []
    for student in students_page.object_list:
        score_list = scores_map.get(student.id, [])
        totals = []
        subject_rows = []
        for sc in score_list:
            ca = getattr(sc, 'ca', 0) or 0
            exam = getattr(sc, 'exam', 0) or 0
            total = ca + exam
            totals.append(total)
            subject_name = getattr(sc, 'subject', None)
            teacher_name = subj_teacher_map.get(subject_name.id, '') if subject_name else ''
            subject_rows.append({
                'subject': str(subject_name) if subject_name else '',
                'ca': ca,
                'exam': exam,
                'total': total,
                'teacher': teacher_name
            })
        avg_total = sum(totals)/len(totals) if totals else None

        # Psychomotor / Affective
        psy = psy_map.get(student.id)
        aff = aff_map.get(student.id)
        psy_summary = [{'field': f, 'value': getattr(psy, f, None)} for f in ['neatness','agility','creativity','sports','handwriting']] if psy else []
        aff_summary = [{'field': f, 'value': getattr(aff, f, None)} for f in ['punctuality','cooperation','behavior','attentiveness','perseverance']] if aff else []

        rows.append({
            'student': student,
            'subject_rows': subject_rows,
            'avg_total': avg_total,
            'psychomotor': psy_summary,
            'affective': aff_summary
        })

    context = {
        'school': school,
        'classes': classes_qs,
        'subjects': subjects_qs,
        'students_page': students_page,
        'rows': rows,
        'paginator': paginator,
        'page_obj': students_page,
        'selected_class': int(class_id) if class_id else None,
        'selected_subject': int(subject_id) if subject_id else None,
        'selected_term': term,
        'selected_session': session,
        'student_q': student_q,
        'TERM_CHOICES': Score.TERM_CHOICES,
        'SESSION_LIST': SESSION_LIST,
    }

    return render(request, 'results/dashboard.html', context)




@login_required
def export_results_excel(request, school_id):
    """
    Export currently filtered dashboard to an Excel (xlsx) file.
    """
    school = get_object_or_404(School, id=school_id)
    # retrieve same filters as dashboard (simple approach)
    class_id = request.GET.get('class_id') or ''
    subject_id = request.GET.get('subject_id') or ''
    term = request.GET.get('term') or ''
    session = request.GET.get('session') or ''

    students = Student.objects.filter(school_class__school=school)
    if class_id:
        students = students.filter(school_class_id=class_id)
    students = students.order_by('user__first_name', 'user__last_name')

    wb = Workbook()
    ws = wb.active
    ws.title = "Results"

    headers = [
        "Admission No", "Student Name", "Class",
        "Subject", "CA", "Exam", "Total", "Grade",
        "Psychomotor(neatness,agility,creativity,sports,handwriting)",
        "Affective(punctuality,cooperation,behavior,attentiveness,perseverance)"
    ]
    ws.append(headers)

    # fetch required data in bulk
    student_ids = [s.id for s in students]
    score_qs = Score.objects.filter(student__id__in=student_ids) if Score else []
    psy_qs = Psychomotor.objects.filter(student__id__in=student_ids)
    aff_qs = Affective.objects.filter(student__id__in=student_ids)

    psy_map = {p.student_id: p for p in psy_qs}
    aff_map = {a.student_id: a for a in aff_qs}

    for student in students:
        row_base = [
            student.admission_no,
            student.full_name(),
            getattr(student.school_class, 'name', '')
        ]
        # For simplicity: join multiple subjects as separate lines or aggregated; here we list first subject if exists
        student_scores = score_qs.filter(student_id=student.id)
        if student_scores.exists():
            for sc in student_scores:
                ca = getattr(sc, 'ca', 0) or 0
                exam = getattr(sc, 'exam', 0) or 0
                total = ca + exam
                subject_name = str(getattr(sc, 'subject', '')) if Subject else ''
                psy = psy_map.get(student.id)
                aff = aff_map.get(student.id)
                psy_str = ",".join(str(getattr(psy, f)) for f in ['neatness','agility','creativity','sports','handwriting']) if psy else ''
                aff_str = ",".join(str(getattr(aff, f)) for f in ['punctuality','cooperation','behavior','attentiveness','perseverance']) if aff else ''
                row = row_base + [subject_name, ca, exam, total, '', psy_str, aff_str]
                ws.append(row)
        else:
            psy = psy_map.get(student.id)
            aff = aff_map.get(student.id)
            psy_str = ",".join(str(getattr(psy, f)) for f in ['neatness','agility','creativity','sports','handwriting']) if psy else ''
            aff_str = ",".join(str(getattr(aff, f)) for f in ['punctuality','cooperation','behavior','attentiveness','perseverance']) if aff else ''
            row = row_base + ['', '', '', '', '', psy_str, aff_str]
            ws.append(row)

    # Set some column widths
    for i, col in enumerate(ws.columns, 1):
        ws.column_dimensions[get_column_letter(i)].width = 20

    # prepare response
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    fname = f"{school.name}_results_{datetime.date.today().isoformat()}.xlsx"
    response['Content-Disposition'] = f'attachment; filename="{fname}"'
    wb.save(response)
    return response


# results/views.py
import io
import base64
import qrcode
from django.apps import apps
from django.conf import settings
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse
from django.template.loader import get_template
from xhtml2pdf import pisa
from django.utils import timezone

# dynamic models
Student = apps.get_model('students', 'Student') if apps.is_installed('students') else apps.get_model('results', 'Student')
Score = apps.get_model('results', 'Score') if apps.is_installed('results') else None
Psychomotor = apps.get_model('results', 'Psychomotor')
Affective = apps.get_model('results', 'Affective')
School = apps.get_model('accounts', 'School')
ResultVerification = apps.get_model('results', 'ResultVerification')

from .utils import grade_from_score


def _render_pdf_from_html(html):
    result = io.BytesIO()
    pdf = pisa.CreatePDF(io.BytesIO(html.encode('utf-8')), dest=result)
    if pdf.err:
        return None
    return result.getvalue()

def _render_pdf_response(template_src, context, filename):
    template = get_template(template_src)
    html = template.render(context)
    pdf_bytes = _render_pdf_from_html(html)
    if not pdf_bytes:
        return HttpResponse("Error generating PDF", status=500)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response

def _get_verify_base(request):
    return getattr(settings, 'SITE_URL', request.build_absolute_uri('/').rstrip('/'))

def _get_school(student):
    # You told me student has direct relationship to school: student.school
    return getattr(student, 'school', None)

def report_card_view(request, student_id):
    """Render the report card (HTML). Also includes a Download PDF button."""
    student = get_object_or_404(Student, id=student_id)
    school = _get_school(student)

    # scores: include subject and subject teacher if present
    scores_qs = Score.objects.filter(student=student).select_related('subject') if Score else []
    scores = []
    totals = []
    for sc in scores_qs:
        ca = getattr(sc, 'ca', 0) or 0
        exam = getattr(sc, 'exam', 0) or 0
        total = ca + exam
        totals.append(total)
        teacher_name = ''
        subj = getattr(sc, 'subject', None)
        if subj:
            teacher = getattr(subj, 'teacher', None)
            teacher_name = teacher.user.get_full_name() if teacher else ''
        scores.append({
            'subject': str(subj) if subj else '',
            'ca': ca, 'exam': exam, 'total': total, 'grade': grade_from_score(total),
            'teacher': teacher_name
        })

    avg_total = sum(totals) / len(totals) if totals else 0
    best_subject = max(scores, key=lambda x: x['total']) if scores else None
    least_subject = min(scores, key=lambda x: x['total']) if scores else None

    # psychomotor/affective
    psychomotor = Psychomotor.objects.filter(student=student).first()
    affective = Affective.objects.filter(student=student).first()

    # verification token & QR
    verification_obj, created = ResultVerification.objects.get_or_create(student=student)
    verify_url = f"{_get_verify_base(request)}/results/verify/{student.admission_no}/?token={verification_obj.verification_token}"
    qr_data_uri = _generate_qr_data_uri(verify_url, box_size=6)

    # auto comments based on average
    if avg_total >= 70:
        teacher_comment = "Excellent performance. Keep it up."
        principal_comment = "Commendable performance."
    elif avg_total >= 50:
        teacher_comment = "Good work, keep improving."
        principal_comment = "Satisfactory; encourage more effort."
    else:
        teacher_comment = "Needs more attention and support."
        principal_comment = "Not acceptable. Intervention required."

    context = {
        'student': student,
        'school': school,
        'scores': scores,
        'avg_total': avg_total,
        'best_subject': best_subject,
        'least_subject': least_subject,
        'psychomotor': psychomotor,
        'affective': affective,
        'qr_data_uri': qr_data_uri,
        'verify_url': verify_url,
        'principal_name': getattr(school, 'principal_name', 'Principal') if school else 'Principal',
        'principal_title': getattr(school, 'principal_title', 'Principal') if school else 'Principal',
        'date_issued': timezone.localdate(),
        'teacher_comment': teacher_comment,
        'principal_comment': principal_comment,
    }

    return render(request, 'results/report_card.html', context)


def report_card_download(request, student_id):
    """Generate the PDF immediately and return as download."""
    student = get_object_or_404(Student, id=student_id)
    school = _get_school(student)

    # reuse logic from report_card_view but render to PDF response
    # build same context as above
    # (to avoid duplication, call report_card_view logic or refactor into helper—here inline for clarity)
    scores_qs = Score.objects.filter(student=student).select_related('subject') if Score else []
    scores = []
    totals = []
    for sc in scores_qs:
        ca = getattr(sc, 'ca', 0) or 0
        exam = getattr(sc, 'exam', 0) or 0
        total = ca + exam
        totals.append(total)
        teacher_name = ''
        subj = getattr(sc, 'subject', None)
        if subj:
            teacher = getattr(subj, 'teacher', None)
            teacher_name = teacher.user.get_full_name() if teacher else ''
        scores.append({
            'subject': str(subj) if subj else '',
            'ca': ca, 'exam': exam, 'total': total, 'grade': grade_from_score(total),
            'teacher': teacher_name
        })
    avg_total = sum(totals) / len(totals) if totals else 0
    best_subject = max(scores, key=lambda x: x['total']) if scores else None
    least_subject = min(scores, key=lambda x: x['total']) if scores else None
    psychomotor = Psychomotor.objects.filter(student=student).first()
    affective = Affective.objects.filter(student=student).first()
    verification_obj, created = ResultVerification.objects.get_or_create(student=student)
    verify_url = f"{_get_verify_base(request)}/results/verify/{student.admission_no}/?token={verification_obj.verification_token}"
    qr_data_uri = _generate_qr_data_uri(verify_url, box_size=6)

    if avg_total >= 70:
        teacher_comment = "Excellent performance. Keep it up."
        principal_comment = "Commendable performance."
    elif avg_total >= 50:
        teacher_comment = "Good work, keep improving."
        principal_comment = "Satisfactory; encourage more effort."
    else:
        teacher_comment = "Needs more attention and support."
        principal_comment = "Not acceptable. Intervention required."

    context = {
        'student': student,
        'school': school,
        'scores': scores,
        'avg_total': avg_total,
        'best_subject': best_subject,
        'least_subject': least_subject,
        'psychomotor': psychomotor,
        'affective': affective,
        'qr_data_uri': qr_data_uri,
        'verify_url': verify_url,
        'principal_name': getattr(school, 'principal_name', 'Principal') if school else 'Principal',
        'principal_title': getattr(school, 'principal_title', 'Principal') if school else 'Principal',
        'date_issued': timezone.localdate(),
        'teacher_comment': teacher_comment,
        'principal_comment': principal_comment,
    }

    filename = f"{student.full_name().replace(' ', '_')}_report_{context['date_issued']}.pdf"
    return _render_pdf_response('results/report_card.html', context, filename)



import io
import base64
import qrcode
from django.shortcuts import get_object_or_404, render


# -------------------------------
# Helper functions
# -------------------------------

def _generate_qr_data_uri(url, box_size=6):
    """
    Generate a base64 data URI of a QR code for the given URL.
    """
    qr = qrcode.QRCode(box_size=box_size, border=1)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode('ascii')


def _build_verification_url(student, token):
    """
    Construct the full verification URL for a student.
    """
    from django.conf import settings
    base_url = getattr(settings, "SITE_URL", "https://techcenter-p2au.onrender.com")
    return f"{base_url}/verify/{student.admission_no}/?token={token}"


# -------------------------------
# Main view
# -------------------------------

from django.shortcuts import get_object_or_404, render
from django.http import HttpResponseBadRequest
from django.conf import settings



def verify_result(request, admission_no):
    """
    Public verification of a student's result.

    URL format:
    /results/verify/<admission_no>/
        ?token=<verification_token>
        &view=term|cumulative
        &term=1|2|3
        &session=2025/2026
    """

    # ---------------------------
    # Fetch query parameters
    # ---------------------------
    token = request.GET.get("token", "").strip()
    view_type = request.GET.get("view", "term").lower()
    selected_term = request.GET.get("term")
    selected_session = request.GET.get("session")

    student = get_object_or_404(Student, admission_no=admission_no)
    school = student.school

    next_term_begins = get_next_term_begins(
        school=school,
        session=selected_session,
        term=selected_term
    )

    # ---------------------------
    # Determine session (fallback)
    # ---------------------------
    if not selected_session:
        selected_session = (
            getattr(settings, "CURRENT_SESSION", None)
            or getattr(student.school, "current_session", None)
            or "2024/2025"
        )

    promotion = (
        PromotionHistory.objects
       .filter(student=student, session__lte=selected_session)
       .order_by('-promoted_on')
       .first()
    )

    exam_class = promotion.old_class if promotion else student.school_class

    base_class_size = Student.objects.filter(school_class=exam_class).count()

    was_promoted_from_exam_class = PromotionHistory.objects.filter(
        student=student,
        old_class=exam_class,
        session=selected_session
    ).exists()

    class_size_at_session = (
        base_class_size + 1 if was_promoted_from_exam_class else base_class_size
    )

    promotion_history = student.promotion_records.order_by('-promoted_on')
    # ---------------------------
    # Verify token
    # ---------------------------
    verification = (
        ResultVerification.objects
        .filter(
            student=student,
            verification_token=token,
            valid=True
        )
        .first()
        if token else None
    )
    is_verified = verification is not None

    # ---------------------------
    # TERM VIEW
    # ---------------------------
    if view_type == "term":
        if not selected_term:
            return HttpResponseBadRequest("Term parameter is required for term view.")

        if selected_term not in ("1", "2", "3"):
            return HttpResponseBadRequest("Invalid term value.")
        


        # IMPORTANT: use Score.objects (NOT student.scores)
        has_scores = Score.objects.filter(
            student=student,
            term=selected_term,
            session=selected_session
        ).exists()

        if not has_scores:
            return HttpResponseBadRequest("Invalid term parameter for this student.")

        context = build_student_result_context(
            student,
            term=selected_term,
            session=selected_session,
            exam_class=exam_class
        )
        
        # Fix for term view: compute best/weak subject
        scores = context.get("scores", [])
        if scores:
            averages = {s['subject']: s['total'] for s in scores}
            context["best_subject"] = max(averages, key=averages.get)
            context["weak_subject"] = min(averages, key=averages.get)
        else:
            context["best_subject"] = context["weak_subject"] = None

        context.update({
            "is_cumulative": False,
            "status": "verified" if is_verified else "invalid",
            "selected_term": selected_term,
            "selected_session": selected_session,
            "exam_class": exam_class
        })

    # ---------------------------
    # CUMULATIVE VIEW
    # ---------------------------
    elif view_type == "cumulative":
        context = build_cumulative_result_context(
            student,
            session=selected_session
        )

        context.update({
            "is_cumulative": True,
            "status": "verified" if is_verified else "invalid",
            "selected_session": selected_session,
        })

    else:
        return HttpResponseBadRequest("Invalid view type.")
    

    

    # ---------------------------
    # Ensure verification exists
    # ---------------------------
    if not verification:
        verification = ResultVerification.objects.create(
            student=student,
            valid=True
        )

    # ---------------------------
    # Media / Common fields
    # ---------------------------
    

    def safe_file_url(field):
        try:
            return field.url if field else None
        except Exception:
            return None
        
    context.update({
        "principal_signature_url": safe_file_url(school.principal_signature),
        "student_photo_url": safe_file_url(student.photo),
        "school_logo_url": safe_file_url(school.logo),
    })

    return render(request, "results/verify_result.html", context)






# results/views.py (append these)
from django.shortcuts import render, get_object_or_404, redirect
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from django.apps import apps
from django.db.models import Q
from django.db.models import Prefetch
from .utils import SESSION_LIST

# dynamic model lookups (adapt to where your models live)
Student = apps.get_model('students', 'Student') if apps.is_installed('students') else apps.get_model('results', 'Student')
SchoolClass = apps.get_model('students', 'SchoolClass')
Score = None
try:
    Score = apps.get_model('results', 'Score')
except Exception:
    Score = None
Psychomotor = apps.get_model('results', 'Psychomotor')
Affective = apps.get_model('results', 'Affective')
Subject = None
try:
    Subject = apps.get_model('results', 'Subject')
except Exception:
    Subject = None




@login_required
def teacher_portal(request):
    """
    Teacher dashboard:
    - Shows classes assigned to teacher and their students
    - Tabs: Overview (students), Psych/Affective summary, Generate Reports
    - Filter by class, term, session, and search by student name/admission
    - Only show subjects assigned to this teacher
    """
    user = request.user
    teacher = getattr(user, 'teacher_profile', None)  # TeacherProfile instance

    if not teacher and not (user.is_staff or user.is_superuser):
        return render(request, 'results/teacher_forbidden.html', status=403)

    is_admin = user.is_staff or user.is_superuser

    # Classes the teacher can access
    if is_admin:
        classes_qs = SchoolClass.objects.all()
    else:
        classes_qs = SchoolClass.objects.filter(
            Q(teachers=teacher) |
            Q(subject_teachers__teacher=teacher) |
            Q(class_teacher=teacher)
        ).distinct()

    # Determine the school for bulk save
    school = None
    if not is_admin and teacher:
        first_class = classes_qs.first()
        if first_class:
            school = first_class.school
    elif is_admin:
        # For admin, pick first school (adjust if you want multi-school support)
        school = School.objects.first()

    # GET filters
    class_id = request.GET.get('class_id')
    term = request.GET.get('term')
    session = request.GET.get('session')
    q = request.GET.get('q', '').strip()
    class_teacher_class_ids = set()

    if teacher and not is_admin:
        class_teacher_class_ids = set(
            SchoolClass.objects.filter(
                class_teacher=teacher
            ).values_list('id', flat=True)
        )

    TERM_LIST = [('1', 'Term 1'), ('2', 'Term 2'), ('3', 'Term 3')]

    # Base student queryset
    students = Student.objects.select_related('user', 'school_class', 'school')

    # Filter by class
    if class_id:
        students = students.filter(school_class_id=class_id)
    else:
        if not is_admin and teacher:
            cls_ids = list(classes_qs.values_list('id', flat=True))
            students = students.filter(school_class_id__in=cls_ids)

    # Search by name/admission
    if q:
        students = students.filter(
            Q(user__first_name__icontains=q) |
            Q(user__last_name__icontains=q) |
            Q(admission_no__icontains=q)
        )

    students = students.order_by('user__first_name', 'user__last_name')

    # Pagination
    page = request.GET.get('page', 1)
    paginator = Paginator(students, 20)
    try:
        students_page = paginator.page(page)
    except:
        students_page = paginator.page(1)

    student_ids = [s.id for s in students_page.object_list]

    # GET SUBJECTS ASSIGNED TO TEACHER
    teacher_subject_ids = None
    if teacher and not is_admin:
        class_ids = list(
            students_page.object_list.values_list(
                'school_class_id',
                flat=True
            )
        )

        cst_qs = ClassSubjectTeacher.objects.filter(
            teacher=teacher,
            school_class_id__in=class_ids
        )

        teacher_subject_ids = list(
            cst_qs.values_list('subject_id', flat=True)
        )

    # SCORE FILTERS
    score_filters = {"student_id__in": student_ids}
    if term:
        score_filters["term"] = term
    if session:
        score_filters["session"] = session

    if teacher_subject_ids is not None:
        score_qs = Score.objects.filter(**score_filters, subject_id__in=teacher_subject_ids).select_related('subject')
    else:
        score_qs = Score.objects.filter(**score_filters).select_related('subject')

    # PSYCHOMOTOR / AFFECTIVE
    psy_qs = Psychomotor.objects.filter(
        student_id__in=student_ids,
        session=session,
        term=term
    )

    aff_qs = Affective.objects.filter(
        student_id__in=student_ids,
        session=session,
        term=term
    )
    if not session or not term:
        psy_qs = Psychomotor.objects.none()
        aff_qs = Affective.objects.none()

    

    psy_map = {p.student_id: p for p in psy_qs}
    aff_map = {a.student_id: a for a in aff_qs}

    # BUILD SCORE MAP
    score_map = {}
    for sc in score_qs:
        score_map.setdefault(sc.student.id, []).append(sc)

    # PREPARE ROWS
    rows = []
    for student in students_page.object_list:
        student_scores = []
        for sc in score_map.get(student.id, []):
            ca = getattr(sc, 'ca', 0) or 0
            exam = getattr(sc, 'exam', 0) or 0
            total = ca + exam
            subj = getattr(sc, 'subject', None)
            teacher_name = ''
            if subj:
                cst = ClassSubjectTeacher.objects.filter(
                    subject=subj,
                    school_class=student.school_class
                ).first()
                if cst and cst.teacher:
                    teacher_name = cst.teacher.user.get_full_name()
            student_scores.append({
                'id': sc.id,
                'subject': str(subj) if subj else '',
                'ca': ca,
                'exam': exam,
                'total': total,
                'teacher': teacher_name
            })

        # Convert Psychomotor & Affective to dict for editable template
        psy_dict = {f: getattr(psy_map.get(student.id), f, 0) for f in ['neatness','agility','handwriting','sports','creativity']} if psy_map.get(student.id) else None
        aff_dict = {f: getattr(aff_map.get(student.id), f, 0) for f in ['punctuality','cooperation','behavior','attentiveness','perseverance']} if aff_map.get(student.id) else None

        rows.append({
            'student': student,
            'scores': student_scores,
            'psychomotor': psy_dict,
            'affective': aff_dict
        })

    class_teacher_classes = SchoolClass.objects.none()

    if teacher and not is_admin:
        class_teacher_classes = SchoolClass.objects.filter(
            class_teacher=teacher
        ).order_by('name')    

    class_teacher_class_ids = set()

    if teacher and not is_admin:
        class_teacher_class_ids = set(
            SchoolClass.objects.filter(
                class_teacher=teacher
            ).values_list('id', flat=True)
        )

    is_class_teacher = False

    if teacher and class_id:
        is_class_teacher = int(class_id) in class_teacher_class_ids    

    context = {
        'teacher': teacher,
        'is_admin': is_admin,
        'classes': classes_qs,
        'students_page': students_page,
        'rows': rows,
        'paginator': paginator,
        'selected_class': int(class_id) if class_id else None,
        'term': term,
        'session': session,
        'TERM_LIST': TERM_LIST,
        'SESSION_LIST': SESSION_LIST,
        'q': q,
        'school': school,  # ✅ This fixes your bulk_save_all URL
        'class_teacher_classes': class_teacher_classes,

        'is_class_teacher': is_class_teacher,
        'class_teacher_class_ids': class_teacher_class_ids,
    }

    return render(request, 'results/teacher_portal.html', context)







@login_required
def bulk_save_all(request, school_id):
    school = get_object_or_404(School, id=school_id)

    teacher = getattr(request.user, "teacher_profile", None)

    if request.method != "POST":
        messages.error(request, "Invalid request method.")
        return redirect('results:teacher_portal')

    # Capture session and term from POST
    session = request.POST.get("session")
    term = request.POST.get("term")

    class_id = request.POST.get("class_id")
    selected_class = None
    is_class_teacher = False

    if class_id and teacher:
        selected_class = get_object_or_404(
            SchoolClass,
            id=class_id,
            school=school
        )

        is_class_teacher = (
            selected_class.class_teacher_id == teacher.id
        )

    if not session or not term:
        messages.error(request, "Missing session or term.")
        return redirect(request.META.get('HTTP_REFERER', 'results:teacher_portal'))

    # ----------------------
    # UPDATE SCORES
    # ----------------------
    for key, value in request.POST.items():
        if key.startswith("ca_") or key.startswith("exam_"):
            try:
                parts = key.split("_")
                field_type = parts[0]  # 'ca' or 'exam'
                score_id = parts[1]
                score = Score.objects.get(id=score_id, school=school)
                if field_type == "ca":
                    score.ca = float(value)
                    exam_value = request.POST.get(f"exam_{score_id}")
                    if exam_value:
                        score.exam = float(exam_value)
                elif field_type == "exam":
                    score.exam = float(value)
                    ca_value = request.POST.get(f"ca_{score_id}")
                    if ca_value:
                        score.ca = float(ca_value)
                # Recalculate total
                score.total = (score.ca or 0) + (score.exam or 0)
                score.save()
            except Score.DoesNotExist:
                continue
            except ValueError:
                messages.warning(request, f"Invalid number for score ID {score_id}.")
                continue

    # ----------------------
    # UPDATE PSYCHOMOTOR
    # ----------------------
    psy_fields = ["neatness", "agility", "handwriting", "sports", "creativity"]
    for student_id in request.POST.getlist("student_ids"):
        try:
            psycho = Psychomotor.objects.get(student_id=student_id, session=session, term=term, school=school)
        except Psychomotor.DoesNotExist:
            psycho = None

        if psycho:
            for field in psy_fields:
                form_field = f"psy_{field}_{student_id}"
                if form_field in request.POST:
                    try:
                        setattr(psycho, field, float(request.POST[form_field]))
                    except ValueError:
                        continue
            psycho.save()

    # ----------------------
    # UPDATE AFFECTIVE
    # ----------------------
    aff_fields = ["punctuality", "cooperation", "behavior", "attentiveness", "perseverance"]
    for student_id in request.POST.getlist("student_ids"):
        try:
            affect = Affective.objects.get(student_id=student_id, session=session, term=term, school=school)
        except Affective.DoesNotExist:
            affect = None

        if affect:
            for field in aff_fields:
                form_field = f"aff_{field}_{student_id}"
                if form_field in request.POST:
                    try:
                        setattr(affect, field, float(request.POST[form_field]))
                    except ValueError:
                        continue
            affect.save()

    messages.success(request, "Student results updated successfully!")
    return redirect(request.META.get('HTTP_REFERER', f'/results/teacher/portal/'))









@login_required
def teacher_student_detail(request, student_id):
    """
    Return a simple student details page (used by teacher portal 'View' action).
    You can use it to open a full report or edit psych/affective.
    """
    student = get_object_or_404(Student, id=student_id)
    psy = Psychomotor.objects.filter(student=student).first()
    aff = Affective.objects.filter(student=student).first()
    scores = Score.objects.filter(student=student).select_related('subject') if Score else []

    # build simple summary
    score_rows = []
    totals = []
    for sc in scores:
        ca = getattr(sc, 'ca', 0) or 0
        exam = getattr(sc, 'exam', 0) or 0
        total = ca + exam
        totals.append(total)
        score_rows.append({
            'subject': getattr(sc, 'subject', None),
            'ca': ca, 'exam': exam, 'total': total
        })
    avg = sum(totals)/len(totals) if totals else None

    return render(request, 'results/teacher_student_detail.html', {
        'student': student,
        'psychomotor': psy,
        'affective': aff,
        'scores': score_rows,
        'avg_total': avg,
    })



# results/views.py (append these imports at top of file if not present)
import io
import base64
import qrcode
from django.apps import apps
from django.conf import settings
from django.shortcuts import render, get_object_or_404, HttpResponse, redirect
from django.template.loader import render_to_string
from xhtml2pdf import pisa
from openpyxl import Workbook
from django.utils import timezone
from django.contrib.auth.decorators import login_required

# utils inside this file (or import from your utils)
import io
import base64
import qrcode
from io import BytesIO

def _generate_qr_data_uri(url: str, box_size: int = 6, border: int = 4) -> str:
    """
    Generate a QR code as a data URI (base64) suitable for embedding in <img>.

    Args:
        url (str): The URL to encode in the QR code.
        box_size (int): Size of each QR box (default 6).
        border (int): Width of border boxes (default 4).

    Returns:
        str: Data URI for use in <img src="...">.
    """
    qr = qrcode.QRCode(
        version=None,  # automatic size
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=box_size,
        border=border,
    )
    qr.add_data(url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")

    # Convert image to base64
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    img_bytes = buffer.getvalue()
    base64_data = base64.b64encode(img_bytes).decode("utf-8")

    # Return as data URI
    return f"data:image/png;base64,{base64_data}"



def _pdf_from_html_string(html):
    result = io.BytesIO()
    pisa_status = pisa.CreatePDF(io.BytesIO(html.encode('utf-8')), dest=result)
    if pisa_status.err:
        return None
    return result.getvalue()

# Export helpers

@login_required
def _get_subject_and_students_for_teacher(request, subject_id):
    """
    Returns (subject, students_qs)
    The teacher must be owner of the subject (or fallback to subject class's students).
    """
    user = request.user
    teacher = getattr(user, 'teacher_profile', None)
    Subject = apps.get_model('results', 'Subject') if apps.is_installed('results') else None
    Student = apps.get_model('students', 'Student') if apps.is_installed('students') else apps.get_model('results','Student')

    if Subject:
        subject = get_object_or_404(Subject, id=subject_id)
        # try to ensure teacher has permission
        allowed = False
        if teacher:
            # common naming: subject.teacher or subject.teachers (M2M). handle both:
            subj_teacher = getattr(subject, 'teacher', None) or (getattr(subject, 'teachers', None) and subject.teachers.first())
            if subj_teacher and getattr(subj_teacher, 'id', None) == getattr(teacher, 'id', None):
                allowed = True
        # fallback: if user is staff/admin allow
        if user.is_staff or user.is_superuser:
            allowed = True

        if not allowed:
            # don't raise; return empty QS
            students_qs = Student.objects.none()
            return subject, students_qs

        # students for this subject — usually by class (subject assigned to a class)
        # Try to get subject.school_class or subject.classes, else select all students in teacher classes
        school_class = getattr(subject, 'school_class', None) or getattr(subject, 'classroom', None)
        if school_class:
            students_qs = Student.objects.filter(school_class=school_class).select_related('user','school')
        else:
            # final fallback: students where teacher == teacher (if you record that)
            students_qs = Student.objects.filter(school=teacher.school) if hasattr(teacher, 'school') else Student.objects.none()

        return subject, students_qs
    else:
        # no Subject model — fallback: return empty
        return None, Student.objects.none()


@login_required
def export_students_excel(request, subject_id):
    """
    Exports Excel for students assigned to the subject teacher.
    """
    Subject, Student = None, None
    subject, students_qs = _get_subject_and_students_for_teacher(request, subject_id)
    Student = apps.get_model('students', 'Student') if apps.is_installed('students') else apps.get_model('results','Student')
    Score = apps.get_model('results','Score') if apps.is_installed('results') else None
    Psychomotor = apps.get_model('results','Psychomotor')
    Affective = apps.get_model('results','Affective')

    wb = Workbook()
    ws = wb.active
    ws.title = "Students"

    # header
    headers = ["Admission No", "Full Name", "Class", "Subject", "CA", "Exam", "Total", 
               "Neatness", "Agility", "Creativity", "Sports", "Handwriting",
               "Punctuality", "Cooperation", "Behavior", "Attentiveness", "Perseverance"]
    ws.append(headers)

    for student in students_qs:
        # gather scores for this student for this subject (if Score has subject FK)
        if Score and subject:
            scores = Score.objects.filter(student=student, subject=subject)
        elif Score:
            scores = Score.objects.filter(student=student)
        else:
            scores = []

        # get psych & aff
        psy = Psychomotor.objects.filter(student=student).first()
        aff = Affective.objects.filter(student=student).first()

        if scores:
            for sc in scores:
                ca = getattr(sc, 'ca', '') or ''
                exam = getattr(sc, 'exam', '') or ''
                total = (ca or 0) + (exam or 0) if isinstance(ca, (int,float)) or isinstance(exam, (int,float)) else ''
                row = [
                    getattr(student, 'admission_no', ''),
                    getattr(student, 'full_name', '') if callable(getattr(student,'full_name',None)) else getattr(student,'full_name','') ,
                    getattr(getattr(student,'school_class',None),'name',''),
                    getattr(getattr(sc,'subject',None),'name',''),
                    ca, exam, total,
                    getattr(psy,'neatness',''), getattr(psy,'agility',''), getattr(psy,'creativity',''), getattr(psy,'sports',''), getattr(psy,'handwriting',''),
                    getattr(aff,'punctuality',''), getattr(aff,'cooperation',''), getattr(aff,'behavior',''), getattr(aff,'attentiveness',''), getattr(aff,'perseverance','')
                ]
                ws.append(row)
        else:
            row = [
                getattr(student, 'admission_no', ''),
                getattr(student, 'full_name', '') if callable(getattr(student,'full_name',None)) else getattr(student,'full_name',''),
                getattr(getattr(student,'school_class',None),'name',''),
                getattr(subject,'name','') if subject else '',
                '', '', '',
                getattr(psy,'neatness',''), getattr(psy,'agility',''), getattr(psy,'creativity',''), getattr(psy,'sports',''), getattr(psy,'handwriting',''),
                getattr(aff,'punctuality',''), getattr(aff,'cooperation',''), getattr(aff,'behavior',''), getattr(aff,'attentiveness',''), getattr(aff,'perseverance','')
            ]
            ws.append(row)

    # prepare response
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    filename = f"students_subject_{subject_id}_{timezone.localdate()}.xlsx"
    response = HttpResponse(output, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response



@login_required
def export_students_pdf(request, subject_id):
    """
    Simple list PDF (one page per student row) for teacher's students.
    """
    subject, students_qs = _get_subject_and_students_for_teacher(request, subject_id)
    Score = apps.get_model('results','Score') if apps.is_installed('results') else None
    Psychomotor = apps.get_model('results','Psychomotor')
    Affective = apps.get_model('results','Affective')

    rows = []
    for student in students_qs:
        scores = Score.objects.filter(student=student, subject=subject) if Score and subject else (Score.objects.filter(student=student) if Score else [])
        total = sum([(getattr(s,'ca',0) or 0) + (getattr(s,'exam',0) or 0) for s in scores]) if scores else 0
        rows.append({
            'student': student,
            'scores': scores,
            'total': total,
            'psychomotor': Psychomotor.objects.filter(student=student).first(),
            'affective': Affective.objects.filter(student=student).first(),
        })

    html = render_to_string('results/export_students_pdf.html', {
        'rows': rows,
        'subject': subject,
        'date': timezone.localdate(),
        'site_url': getattr(settings,'SITE_URL', request.build_absolute_uri('/').rstrip('/')),
    })
    pdf_bytes = _pdf_from_html_string(html)
    if not pdf_bytes:
        return HttpResponse("Error generating PDF", status=500)
    fname = f"students_subject_{subject_id}_{timezone.localdate()}.pdf"
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{fname}"'
    return response

@login_required
def export_students_detailed_pdf(request, subject_id):
    """
    Detailed PDF: one full-report per student using your existing report_card template.
    Concatenates multiple student report HTMLs then renders to PDF.
    """
    subject, students_qs = _get_subject_and_students_for_teacher(request, subject_id)
    # reuse existing report_card.html to build concatenated HTML
    student_report_template = 'results/report_card.html'
    parts = []
    for student in students_qs:
        # ensure verification token exists & QR prepared (as earlier logic)
        ResultVerification = apps.get_model('results','ResultVerification')
        verification_obj, created = ResultVerification.objects.get_or_create(student=student)
        base = getattr(settings, 'SITE_URL', request.build_absolute_uri('/').rstrip('/'))
        verify_url = f"{base}/results/verify/{student.admission_no}/?token={verification_obj.verification_token}"
        qr_data_uri = _generate_qr_data_uri(verify_url, box_size=6)

        school = getattr(student, 'school', None)
        psychomotor = apps.get_model('results','Psychomotor').objects.filter(student=student).first()
        affective = apps.get_model('results','Affective').objects.filter(student=student).first()
        scores_qs = apps.get_model('results','Score').objects.filter(student=student) if apps.is_installed('results') else []

        ctx = {
            'student': student,
            'school': school,
            'scores': [{
                'subject': getattr(s,'subject',None).name if getattr(s,'subject',None) else '',
                'ca': getattr(s,'ca',0),
                'exam': getattr(s,'exam',0),
                'total': (getattr(s,'ca',0) or 0) + (getattr(s,'exam',0) or 0)
            } for s in scores_qs],
            'psychomotor': psychomotor,
            'affective': affective,
            'qr_data_uri': qr_data_uri,
            'verify_url': verify_url,
            'principal_name': getattr(school,'principal_name','Principal') if school else 'Principal',
            'principal_title': getattr(school,'principal_title','Principal') if school else 'Principal',
            'date_issued': timezone.localdate(),
            'teacher_comment': '',
            'principal_comment': '',
        }
        parts.append(render_to_string(student_report_template, ctx))

    # join parts (xhtml2pdf can render concatenated HTML)
    big_html = "<div style='page-break-after: always;'>".join(parts)
    pdf_bytes = _pdf_from_html_string(big_html)
    if not pdf_bytes:
        return HttpResponse("Error generating detailed PDF", status=500)
    fname = f"students_subject_detailed_{subject_id}_{timezone.localdate()}.pdf"
    resp = HttpResponse(pdf_bytes, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{fname}"'
    return resp



# results/views.py (append or merge)
import io
import base64
import qrcode
from django.apps import apps
from django.conf import settings
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse, Http404
from django.template.loader import get_template
from xhtml2pdf import pisa
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.db.models import Sum, F


ResultVerification = apps.get_model('results', 'ResultVerification')

# grading util (copy or import your existing)
def grade_from_score(total):
    if total >= 70: return 'A'
    if total >= 60: return 'B'
    if total >= 50: return 'C'
    if total >= 45: return 'D'
    return 'F'

def _generate_qr_data_uri(url, box_size=8):
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_Q,
        box_size=box_size,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _pdf_from_html_string(html):
    result = io.BytesIO()
    pisa_status = pisa.CreatePDF(io.BytesIO(html.encode('utf-8')), dest=result)
    if pisa_status.err:
        return None
    return result.getvalue()




from django.db.models import Sum, F
from .utils import SESSION_LIST  
@portal_required("results")
@login_required
def student_portal(request):
    user = request.user
    student = getattr(user, 'student_profile', None)
    if not student:
        raise Http404("Student profile not found.")

    # ---------------- SESSION FILTERING (HARDCODED SOURCE) ----------------
    sessions = SESSION_LIST

    selected_session = request.GET.get("session")

    # Default to student's own session if nothing selected 
    if not selected_session:
        selected_session = student.session

    # ---------------- SUBJECTS FILTERED BY SESSION ----------------
    subjects = Subject.objects.filter(
        scores__student=student,
        scores__session=selected_session
    ).distinct()

    term_list = [
        {"label": "First Term", "key": "first_term", "num": 1},
        {"label": "Second Term", "key": "second_term", "num": 2},
        {"label": "Third Term", "key": "third_term", "num": 3},
    ]

    terms_available = {}
    term_counts = {}
    completed_terms = 0

    cumulative_scores = {}

    # ---------------- BUILD CUMULATIVE SCORES ----------------
    for subject in subjects:
        cumulative_scores[subject.id] = {
            "subject": subject.name,
            "term_scores": {},
            "total": 0
        }
        for term in term_list:
            score_obj = Score.objects.filter(
                student=student,
                term=term['num'],
                subject=subject,
                session=selected_session
            ).first()

            total = (score_obj.ca or 0) + (score_obj.exam or 0) if score_obj else 0
            cumulative_scores[subject.id]["term_scores"][term['num']] = total
            cumulative_scores[subject.id]["total"] += total

    # ---------------- TERM COUNTS & AVAILABILITY ----------------
    for term in term_list:
        count_scores = Score.objects.filter(
            student=student,
            term=term['num'],
            session=selected_session
        ).count()

        term_counts[term['num']] = count_scores
        terms_available[term['key']] = count_scores > 0

        if count_scores > 0:
            completed_terms += 1

    progress_percent = int((completed_terms / 3) * 100)

    # ---------------- PREPARE RESULTS BUTTONS ----------------
    results = []
    for term in term_list:
        representative_score = Score.objects.filter(
            student=student,
            term=term['num'],
            session=selected_session
        ).first()

        results.append({
            'term': term['num'],
            'session': selected_session,
            'rep_score_id': representative_score.id if representative_score else None,
            'get_term_display': term['label']
        })

    # ---------------- BEST / WORST SUBJECTS ----------------
    best_subject_overall = max(cumulative_scores.values(), key=lambda x: x['total'], default=None)
    least_subject_overall = min(cumulative_scores.values(), key=lambda x: x['total'], default=None)

    overall_total = sum(x['total'] for x in cumulative_scores.values())
    avg_total = overall_total / len(subjects) if subjects else 0

    cumulative_available = any(terms_available.values())

    # ---------------- CONTEXT ----------------
    context = {
        'student': student,
        'school': student.school,
        'photo_url': student.photo.url if student.photo else None,

        'results': results,
        'sessions': sessions,
        'selected_session': selected_session,

        'term_list': term_list,
        'terms_available': terms_available,
        'term_counts': term_counts,
        'terms_completed': completed_terms,
        'progress_percent': progress_percent,
        'cumulative_available': cumulative_available,
        'cumulative_scores': cumulative_scores,
        'overall_total': overall_total,
        'avg_total': avg_total,
        'best_subject_overall': best_subject_overall,
        'least_subject_overall': least_subject_overall,
    }

    return render(request, 'results/student_portal.html', context)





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

# models (adjust import path if your apps differ)
from .models import Score, Psychomotor, Affective, ResultComment, ResultVerification
    # optional, only if you have separate app; else use student.school

# ---------- Grade function (uses your scale) ----------

# ---------- Randomized comments pool (5 each) ----------







import random
from .models import SchoolGradeComment
from .comments import PRINCIPAL_COMMENTS, TEACHER_COMMENTS
from .utils import get_pronouns
from itertools import cycle
from attendance.models import Attendance

# Store rotation state globally (memory-safe)
COMMENT_ROTATION_CACHE = {}


def rotate_list(key, items):
    """Rotate through a list without repeating the same item every time."""
    if key not in COMMENT_ROTATION_CACHE:
        COMMENT_ROTATION_CACHE[key] = cycle(items)
    return next(COMMENT_ROTATION_CACHE[key])


def apply_placeholders(template, student, term, session):
    pronouns = get_pronouns(student)

    return template.format(
        name=student.user.get_full_name(),
        first_name=student.user.first_name,
        term=str(term),
        session=str(session),
        pronoun=pronouns["pronoun"],
        possessive=pronouns["possessive"],
        objective=pronouns["objective"]
    )


import random


def get_random_comment(
    school, student, grade, term, session, comment_type, average=None
):
    """
    Uses the actual grade when it is A, B, C, D or F.
    For other grade labels, uses the student's average
    to determine the comment category.
    """

    from .models import SchoolGradeComment

    comment_categories = {"A", "B", "C", "D", "F"}

    grade = str(grade or "").strip().upper()

    # Use the actual grade if it is one of the five categories.
    # Otherwise, fall back to the student's average.
    comment_category = (
        grade
        if grade in comment_categories
        else get_grade_letter(average if average is not None else 0)
    )

    # First try comments saved for the actual grade.
    # If none exist, try the derived comment category.
    grades_to_try = [grade]

    if comment_category != grade:
        grades_to_try.append(comment_category)

    for lookup_grade in grades_to_try:

        qs = SchoolGradeComment.objects.filter(
            school=school,
            grade=lookup_grade,
            comment_type=comment_type
        )

        # Prefer class-specific comments.
        if student.school_class:
            class_qs = qs.filter(
                SchoolClass=student.school_class
            )

            if class_qs.exists():
                qs = class_qs

        comment_list = list(
            qs.values_list("text", flat=True)
        )

        if comment_list:
            selected = rotate_list(
                f"{school.id}-{comment_type}-{lookup_grade}",
                comment_list
            )

            return apply_placeholders(
                selected, student, term, session
            )

    # Use the existing personalised comment dictionaries.
    if comment_type == "principal":
        default_list = PRINCIPAL_COMMENTS.get(
            comment_category, []
        )
    else:
        default_list = TEACHER_COMMENTS.get(
            comment_category, []
        )

    if default_list:
        selected = random.choice(default_list)

        return apply_placeholders(
            selected, student, term, session
        )

    return apply_placeholders(
        "Keep improving, {name}.",
        student, term, session
    )




# results/views.py
from django.shortcuts import render, redirect
from django.contrib import messages
from .forms import GradeSettingForm
from .models import GradeSetting


from django.forms import modelformset_factory
from django.forms import modelformset_factory
from django.db import transaction
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect


@login_required
def grade_settings(request, school_id):

    school = request.user.school
    school_classes = list(
        SchoolClass.objects.filter(school=school)
    )

    GradeFormSet = modelformset_factory(
        GradeSetting,
        form=GradeSettingForm,
        extra=0,
        can_delete=True,
        fields=(
            'SchoolClass',
            'grade',
            'min_score',
            'interpretation'
        )
    )

    # Load each grade setting together with its related class.
    queryset = (
        GradeSetting.objects
        .filter(school=school)
        .select_related('SchoolClass')
        .order_by('id')
    )

    if request.method == "POST":

        formset = GradeFormSet(
            request.POST,
            queryset=queryset,
            form_kwargs={
                'school': school,
                'school_classes': school_classes
            }
        )

        if formset.is_valid():

            with transaction.atomic():

                instances = formset.save(commit=False)

                # Delete marked records.
                for obj in formset.deleted_objects:
                    obj.delete()

                # Save changed and new records.
                for obj in instances:
                    obj.school = school
                    obj.save()

                formset.save_m2m()

            messages.success(
                request,
                "Grade settings updated successfully."
            )

            return redirect(
                "results:grade_settings",
                school.id
            )

        messages.error(
            request,
            "Please fix the errors below."
        )

    else:

        formset = GradeFormSet(
            queryset=queryset,
            form_kwargs={
                'school': school,
                'school_classes': school_classes
            }
        )

    return render(
        request,
        "results/grade_settings.html",
        {
            "formset": formset,
            "school": school
        }
    )




@login_required
def grade_settings_overview(request, school_id):
    if request.user.school.id != school_id:
        messages.error(request, "Access denied.")
        return redirect("school_admin:admin_dashboard")

    school = request.user.school

    classes = SchoolClass.objects.filter(
        school=school
    ).order_by("name")

    selected_class_id = request.GET.get("class")

    grade_qs = GradeSetting.objects.filter(
        school=school
    ).select_related(
        "SchoolClass"
    ).order_by(
        "SchoolClass__name",
        "-min_score"
    )

    if selected_class_id:
        grade_qs = grade_qs.filter(
            SchoolClass_id=selected_class_id
        )

    # AJAX request
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        grades_data = []

        for grade in grade_qs:
            grades_data.append({
                "class_name": grade.SchoolClass.name,
                "grade": grade.grade,
                "min_score": grade.min_score,
                "interpretation": grade.interpretation or "N/A",
                "principal_comment": getattr(
                    grade,
                    "principal_comment",
                    ""
                ) or "No principal comment",
                "teacher_comment": getattr(
                    grade,
                    "teacher_comment",
                    ""
                ) or "No teacher comment",
            })

        return JsonResponse({
            "grades": grades_data
        })

    return render(request, "results/grade_settings_overview.html", {
        "school": school,
        "classes": classes,
        "selected_class_id": selected_class_id,
        "grade_settings": grade_qs,
    })


# ---------- helper: choose and save comments ----------
def get_grade_letter(avg):
    if avg >= 70: return 'A'
    if avg >= 60: return 'B'
    if avg >= 50: return 'C'
    if avg >= 45: return 'D'
    return 'F'

def _generate_qr_data_uri(url, box_size=8):
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_Q,
        box_size=box_size,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


# ---------- MAIN VIEW (HTML) ----------
from django.db.models import F, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
import random
from results.models import Score, Psychomotor, Affective, ResultComment, ResultVerification, ClassSubjectTeacher
from django.conf import settings

from django.db.models import F, Sum
from django.utils import timezone
from .models import (
    Score, Psychomotor, Affective, ResultComment, ResultVerification, ClassSubjectTeacher
)
from .utils import SESSION_LIST, interpret_grade

from collections import defaultdict

from django.db.models import Sum, F, Q, Count

import re


def get_class_arm_base(class_name):
    """
    Extract the common class name from an arm.

    Examples:
        JSS2A       -> JSS2
        JSS 2 A     -> JSS2
        SS3 Orange  -> SS3
        SS3 Blue    -> SS3
        SS 3 Gold   -> SS3

    Returns None if the class name cannot be
    confidently identified as an arm.
    """

    if not class_name:
        return None

    name = str(class_name).strip().upper()

    match = re.match(
        r"^(.*?\d+)\s*([A-Z][A-Z0-9_-]*)$",
        name
    )

    if not match:
        return None

    base_name = re.sub(
        r"[^A-Z0-9]",
        "",
        match.group(1)
    )

    arm_name = match.group(2)

    if not base_name or not arm_name:
        return None

    return base_name


def build_student_result_context(
    student,
    term,
    session,
    exam_class,
    shared_cache=None,
    include_qr=True,
    include_attendance=True,
    include_next_term=True,
):
    """
    Build the context for a student's result for a specific term and session only.
    NO fallback to another session.

    shared_cache is optional. Bulk result views can pass the same dictionary
    for every student so class-level database work is reused.
    """

    if session not in SESSION_LIST:
        raise ValueError(f"Invalid session supplied: {session}")

    total = 0

    if shared_cache is None:
        shared_cache = {}

    # -------------------------------------------------
    # Determine the student's actual examination class
    # -------------------------------------------------
    exam_class_id = (
        Score.objects
        .filter(student=student, term=term, session=session)
        .values_list("school_class", flat=True)
        .first()
    )

    if exam_class_id:
        exam_class = SchoolClass.objects.filter(id=exam_class_id).first()
    else:
        exam_class = student.school_class

    school = student.school

    # Cache key for data shared by students in the same class,
    # school, term and session.
    class_cache_key = (
        school.id,
        exam_class.id if exam_class else None,
        term,
        session,
    )

    # -------------------------------------------------
    # Load shared class-level data only once
    # -------------------------------------------------
    if class_cache_key not in shared_cache:

        score_setting = getattr(exam_class, "score_setting", None)

        show_position = (
            score_setting.show_position
            if score_setting else True
        )

        show_teacher_on_result = getattr(
            exam_class,
            "show_teacher_on_result",
            True
        )

        # ---------------------------------------------
        # Class ranking
        # Preserve the original ranking expression.
        # ---------------------------------------------
        class_qs = (
            Score.objects
            .filter(
                term=term,
                session=session,
                school_class=exam_class
            )
            .values("student")
            .annotate(total=Sum(F("ca") + F("exam")))
        )

        ranking = sorted(
            class_qs,
            key=lambda x: x["total"] or 0,
            reverse=True
        )

        position_map = {
            row["student"]: index
            for index, row in enumerate(ranking, start=1)
        }

        # ---------------------------------------------
        # Class size
        # Preserve the original filters exactly.
        # ---------------------------------------------
        class_size = (
            Score.objects
            .filter(
                session=session,
                school_class=exam_class
            )
            .values("student")
            .distinct()
            .count()
        )

                # ---------------------------------------------
        # Combined class-arm ranking and average
        # ---------------------------------------------

        combine_arms = getattr(
            exam_class,
            "combine_arms",
            False
        )

        show_arm_position = getattr(
            exam_class,
            "show_arm_position",
            True
        )

        show_overall_position = (
            combine_arms
            and getattr(exam_class, "show_overall_position", True)
        )

        show_combined_average = (
            combine_arms
            and getattr(exam_class, "show_combined_average", True)
        )

        combined_position_map = {}
        combined_class_size = 0
        combined_class_average = None

        if combine_arms and exam_class:

            base_class = get_class_arm_base(exam_class.name)

            # Always include the student's own class.
            # This also handles classes without arm names,
            # such as JSS2, SS1 or Primary 5.
            matching_arm_ids = [exam_class.id]

            # Find sibling arms only when a common base
            # class can be identified.
            if base_class:

                school_classes = SchoolClass.objects.filter(
                    school=school
                ).only("id", "name")

                matching_arm_ids = list({
                    cls.id
                    for cls in school_classes
                    if get_class_arm_base(cls.name) == base_class
                })

                # Safety: never exclude the student's own class.
                if exam_class.id not in matching_arm_ids:
                    matching_arm_ids.append(exam_class.id)

            combined_cache_key = (
                "combined_arms",
                school.id,
                base_class or f"class_{exam_class.id}",
                term,
                session,
            )

            if combined_cache_key not in shared_cache:

                # Get scores from the current class and all
                # matching sibling arms.
                combined_rows = list(
                    Score.objects.filter(
                        term=term,
                        session=session,
                        school_class_id__in=matching_arm_ids,
                    )
                    .filter(Q(ca__gt=0) | Q(exam__gt=0))
                    .values("student")
                    .annotate(
                        total=Sum(F("ca") + F("exam")),
                        subject_count=Count("id"),
                    )
                )

                # Rank students across all matching arms.
                combined_ranking = sorted(
                    combined_rows,
                    key=lambda x: x["total"] or 0,
                    reverse=True,
                )

                combined_position_map = {
                    row["student"]: index
                    for index, row in enumerate(
                        combined_ranking,
                        start=1,
                    )
                }

                # Count distinct students with recorded scores.
                combined_class_size = len(combined_ranking)

                # Calculate the average of individual student
                # averages across all matching arms.
                student_averages = [
                    (row["total"] or 0) / row["subject_count"]
                    for row in combined_rows
                    if row["subject_count"]
                ]

                combined_class_average = (
                    sum(student_averages) / len(student_averages)
                    if student_averages else None
                )

                shared_cache[combined_cache_key] = {
                    "position_map": combined_position_map,
                    "class_size": combined_class_size,
                    "class_average": (
                        round(combined_class_average, 2)
                        if combined_class_average is not None
                        else None
                    ),
                }
            
            combined_data = shared_cache[combined_cache_key]

            combined_position_map = combined_data["position_map"]
            combined_class_size = combined_data["class_size"]
            combined_class_average = combined_data["class_average"]

        # ---------------------------------------------
        # End combined class-arm calculations
        # ---------------------------------------------

        # ---------------------------------------------
        # Subject teacher assignments
        # ---------------------------------------------
        cst_map = {
            cst.subject_id: cst
            for cst in ClassSubjectTeacher.objects.filter(
                school_class=exam_class
            ).select_related("teacher", "teacher__user")
        }

        # ---------------------------------------------
        # School grade settings
        # ---------------------------------------------
        grade_settings = list(
            GradeSetting.objects.filter(
                school=school
            ).order_by("-min_score")
        )

        grade_interpretations_map = {
            (gs.SchoolClass_id, gs.grade): gs.interpretation
            for gs in grade_settings
        }

        # ---------------------------------------------
        # Class-specific grade legend
        # ---------------------------------------------
        grade_legend = [
            gs for gs in grade_settings
            if gs.SchoolClass_id == (
                exam_class.id if exam_class else None
            )
        ]

        # ---------------------------------------------
        # Subject class averages
        #
        # Previously this ran one Score query for
        # every subject. Now it retrieves the relevant
        # rows in one query and calculates the same
        # averages in Python.
        # ---------------------------------------------
        class_score_rows = Score.objects.filter(
            term=term,
            session=session,
            school_class=exam_class
        ).values("subject_id", "ca", "exam")

        subject_totals = defaultdict(float)
        subject_counts = defaultdict(int)

        for row in class_score_rows:
            subject_total = (
                (row["ca"] or 0) +
                (row["exam"] or 0)
            )

            subject_totals[row["subject_id"]] += subject_total
            subject_counts[row["subject_id"]] += 1

        class_avg_map = {
            subject_id: (
                subject_totals[subject_id] / subject_counts[subject_id]
            )
            if subject_counts[subject_id] else 0
            for subject_id in subject_totals
        }

        shared_cache[class_cache_key] = {
            "show_position": show_position,
            "show_teacher_on_result": show_teacher_on_result,

            "show_arm_position": show_arm_position,
            "show_overall_position": show_overall_position,
            "show_combined_average": show_combined_average,
            "combined_position_map": combined_position_map,
            "combined_class_size": combined_class_size,
            "combined_class_average": combined_class_average,
            
            "ca_max": score_setting.ca_max if score_setting else 0,
            "exam_max": score_setting.exam_max if score_setting else 0,
            "position_map": position_map,
            "class_size": class_size,
            "cst_map": cst_map,
            "grade_settings": grade_settings,
            "grade_interpretations_map": grade_interpretations_map,
            "grade_legend": grade_legend,
            "class_avg_map": class_avg_map,
        }

    class_data = shared_cache[class_cache_key]
    show_arm_position = class_data["show_arm_position"]
    show_overall_position = class_data["show_overall_position"]
    show_combined_average = class_data["show_combined_average"]

    combined_position = class_data[
        "combined_position_map"
    ].get(student.id)

    combined_class_size = class_data["combined_class_size"]
    combined_class_average = class_data["combined_class_average"]

    show_position = class_data["show_position"]
    show_teacher_on_result = class_data["show_teacher_on_result"]
    ca_max = class_data["ca_max"]
    exam_max = class_data["exam_max"]
    position = class_data["position_map"].get(student.id)
    class_size_at_session = class_data["class_size"]
    cst_map = class_data["cst_map"]
    grade_settings = class_data["grade_settings"]
    grade_interpretations_map = class_data["grade_interpretations_map"]
    grade_legend = class_data["grade_legend"]
    class_avg_map = class_data["class_avg_map"]

    # -------------------------------------------------
    # Grade calculation using the same grade-setting
    # rules as grade_from_score_dynamic()
    # -------------------------------------------------
    def get_cached_grade(score):
        for setting in grade_settings:
            if (
                setting.min_score is not None
                and setting.min_score <= score
                and (
                    exam_class is None
                    or setting.SchoolClass_id == exam_class.id
                )
            ):
                return setting.grade

        return "F"

    # -------------------------------------------------
    # Student scores
    # -------------------------------------------------
    scores_qs = list(
        Score.objects.filter(
            student=student,
            term=term,
            session=session,
            school_class=exam_class
        )
        .filter(Q(ca__gt=0) | Q(exam__gt=0))
        .select_related("subject", "school")
        .order_by("subject__name")
    )

    scores = []
    overall_total = 0
    class_has_ca = False

    for s in scores_qs:
        ca = s.ca or 0
        exam = s.exam or 0
        total = ca + exam

        overall_total += total

        if ca > 0:
            class_has_ca = True

        cst = cst_map.get(s.subject_id)

        teacher_name = (
            cst.teacher.user.get_full_name()
            if cst and cst.teacher else "N/A"
        )

        grade = get_cached_grade(total)

        class_average = class_avg_map.get(s.subject_id, 0)

        grade_interpretation = (
            grade_interpretations_map.get(
                (exam_class.id, grade)
            )
            if exam_class else None
        ) or interpret_grade(grade)

        scores.append({
            "subject": s.subject.name,
            "ca": ca,
            "exam": exam,
            "total": total,
            "class_average": round(class_average, 2),
            "grade": grade,
            "grade_interpretation": grade_interpretation,
            "teacher": teacher_name,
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
    # Next term date
    # -------------------------------------------------
    next_term_begins = None

    if include_next_term:
        next_term_begins = get_next_term_begins(
            school=school,
            session=session,
            term=term
        )

    # -------------------------------------------------
    # Psychomotor and affective records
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

    # -------------------------------------------------
    # Result comments
    # Preserve the existing locking and update logic.
    # -------------------------------------------------
        # -------------------------------------------------
    # Result comments
    # Generate new comments only when the average
    # moves into a different grade band.
    # -------------------------------------------------
    
    result_comment = ResultComment.objects.filter(
        student=student,
        term=term,
        session=session
    ).first()

    final_grade = get_cached_grade(avg)

    comment_categories = {"A", "B", "C", "D", "F"}

    comment_category = (
        final_grade
        if str(final_grade).strip().upper() in comment_categories
        else get_grade_letter(avg)
    )

    if not result_comment:

        principal_comment = get_random_comment(
            school=school,
            student=student,
            grade=final_grade,
            term=term,
            session=session,
            comment_type="principal",
            average=avg,
        )

        teacher_comment = get_random_comment(
            school=school,
            student=student,
            grade=final_grade,
            term=term,
            session=session,
            comment_type="teacher",
            average=avg,
        )

        ResultComment.objects.create(
            student=student,
            school=school,
            term=term,
            session=session,
            grade_band=comment_category,
            principal_comment=principal_comment,
            teacher_comment=teacher_comment,
            is_locked=False,
        )

    elif result_comment.is_locked:

    # Never automatically change locked comments.
        principal_comment = result_comment.principal_comment
        teacher_comment = result_comment.teacher_comment

    else:

    # Detect old generic fallback comments.
        old_generic_comment = (
            (result_comment.principal_comment or "")
            .strip().lower().startswith("keep improving")
            or
            (result_comment.teacher_comment or "")
            .strip().lower().startswith("keep improving")
        )

        if (
            result_comment.grade_band != comment_category
            or old_generic_comment
        ):

            principal_comment = get_random_comment(
                school=school,
                student=student,
                grade=final_grade,
                term=term,
                session=session,
                comment_type="principal",
                average=avg,
            )

            teacher_comment = get_random_comment(
                school=school,
                student=student,
                grade=final_grade,
                term=term,
                session=session,
                comment_type="teacher",
                average=avg,
            )

            result_comment.grade_band = comment_category
            result_comment.principal_comment = principal_comment
            result_comment.teacher_comment = teacher_comment

            result_comment.save(update_fields=[
                "grade_band",
                "principal_comment",
                "teacher_comment",
            ])

        else:

        # Keep existing personalised comments when the
        # comment category has not changed.
            principal_comment = result_comment.principal_comment
            teacher_comment = result_comment.teacher_comment

        # Backfill older records without changing their comments.
            if not result_comment.grade_band:
                result_comment.grade_band = comment_category
                result_comment.save(update_fields=["grade_band"])


    # -------------------------------------------------
    # Result verification
    # Preserve existing verification behaviour.
    # -------------------------------------------------
    qr_data_uri = None

    if include_qr:

        verification_obj = (
            ResultVerification.objects
            .filter(student=student)
            .first()
        )

        if not verification_obj:
            verification_obj = ResultVerification.objects.create(
                student=student,
                valid=True
            )

        base = getattr(
            settings,
            "SITE_URL",
            "https://techcenter-p2au.onrender.com"
        )

        verify_url = (
            f"{base}/results/verify/{student.admission_no}/"
            f"?token={verification_obj.verification_token}"
            f"&view=term"
            f"&term={term}"
            f"&session={session}"
        )

        qr_data_uri = _generate_qr_data_uri(
            verify_url,
            box_size=6
        )

    # -------------------------------------------------
    # School images and signatures
    # -------------------------------------------------
    principal_signature_url = (
        school.principal_signature.url
        if school and school.principal_signature
        else None
    )

    school_logo_url = (
        school.logo.url
        if school and school.logo
        else None
    )

    # -------------------------------------------------
    # Attendance
    # One aggregation query instead of two count queries.
    # -------------------------------------------------
    total_days = 0
    present_days = 0
    attendance_percent = 0

    if include_attendance:

        attendance_data = Attendance.objects.filter(
            student=student,
            term=term,
            session=session
        ).aggregate(
            total_days=Count("id"),
            present_days=Count(
                "id",
                filter=Q(status="present")
            )
        )

        total_days = attendance_data["total_days"] or 0
        present_days = attendance_data["present_days"] or 0

        attendance_percent = (
            round((present_days / total_days) * 100, 1)
            if total_days else 0
        )

    # -------------------------------------------------
    # Return the existing result context
    # -------------------------------------------------
    return {
        "student": student,
        "school": school,
        "scores": scores,
        "next_term_begins": next_term_begins,
        "overall_total": overall_total,
        "avg": avg,
        "position": position,
        "show_position": show_position,
        "show_arm_position": show_arm_position,

        "show_overall_position": show_overall_position,
        "combined_position": combined_position,
        "combined_class_size": combined_class_size,

        "show_combined_average": show_combined_average,
        "combined_class_average": combined_class_average,
        "class_size": class_size_at_session,
        "best_subject": best_subject,
        "least_subject": least_subject,
        "psychomotor": (
            {
                f: getattr(psychomotor, f, 0)
                for f in [
                    "neatness",
                    "agility",
                    "handwriting",
                    "sports",
                    "creativity"
                ]
            }
            if psychomotor else None
        ),
        "affective": (
            {
                f: getattr(affective, f, 0)
                for f in [
                    "punctuality",
                    "cooperation",
                    "behavior",
                    "attentiveness",
                    "perseverance"
                ]
            }
            if affective else None
        ),
        "principal_comment": principal_comment,
        "teacher_comment": teacher_comment,
        "qr_data_uri": qr_data_uri,
        "principal_signature_url": principal_signature_url,
        "school_logo_url": school_logo_url,
        "date_issued": timezone.localdate(),
        "sessions": SESSION_LIST,
        "selected_session": session,
        "selected_term": term,
        "exam_class": exam_class,
        "class_has_ca": class_has_ca,
        "ca_max": ca_max,
        "exam_max": exam_max,
        "show_teacher_on_result": show_teacher_on_result,
        "attendance_total": total_days,
        "attendance_present": present_days,
        "attendance_percent": attendance_percent,
        "grade_legend": grade_legend,
    }



@login_required
def student_view_result(request, result_id):
    user = request.user

    # 🔹 Fetch the score and the associated student
    rep = get_object_or_404(Score.objects.select_related("student"), id=result_id)
    student = rep.student

    # 🔹 Role-based access
    if user.is_student_user:
        # Students can only view their own result
        if student.id != getattr(user, "student_profile", None).id:
            raise Http404("Not allowed.")
    elif user.is_schooladmin or user.is_superadmin:
        # School admins and superadmins can view any result
        pass
    else:
        # Other roles (teacher, accountant, etc.) are blocked
        return render(request, "results/student_result_error.html", {
            "message": "You are not allowed to view this result."
        })

    # 🔹 Block access if result is restricted
    if getattr(student, "is_result_blocked", False):
        return render(request, "results/result_blocked.html", {
            "student": student,
            "reason": student.block_reason or "Your result access has been restricted."
        })

    # 🔹 Determine session & term
    selected_session = request.GET.get("session") or rep.session
    if selected_session not in SESSION_LIST:
        selected_session = rep.session
    selected_term = rep.term    

    # 🔹 Determine class via promotion history
    promotion = (
        PromotionHistory.objects
        .filter(student=student, session__lte=selected_session)
        .order_by('-promoted_on')
        .first()
    )
    exam_class = promotion.old_class if promotion else student.school_class

    # 🔹 Build result context
    context = build_student_result_context(
        student,
        term=selected_term,
        session=selected_session,
        exam_class=exam_class
    )
    context.update({
        "term": selected_term,
        "session": selected_session,
        "sessions": SESSION_LIST
    })

    return render(request, "results/student_result.html", context)





import io
import base64
from django.http import HttpResponse, Http404
from django.template.loader import get_template
from xhtml2pdf import pisa
from django.shortcuts import get_object_or_404


@portal_required("results")
@login_required
def student_result_download(request, result_id):
    user = request.user
    student = getattr(user, "student_profile", None)

    if not student:
        raise Http404("Student profile not found.")

    # ---------- BACKEND BLOCK ENFORCEMENT ----------
    if getattr(student, "is_result_blocked", False):
        return render(request, "results/result_blocked.html", {
            "student": student,
            "reason": student.block_reason or "Your access to this result has been restricted."
        })
    # -----------------------------------------------

    # Get the specific score record
    rep = get_object_or_404(Score, id=result_id)
    if rep.student_id != student.id:
        raise Http404("Not allowed.")

    # ---------- SESSION HANDLING ----------
    selected_session = request.GET.get("session") or rep.session
    if selected_session not in SESSION_LIST:
        # fallback to rep.session if selected session is invalid
        selected_session = rep.session

    term = rep.term

    # Build context for PDF
    context = build_student_result_context(student, term, selected_session)
    context.update({
        "term": term,
        "selected_term": term,
        "session": selected_session,
        "selected_session": selected_session,
    })

    # ---------------- Add student photo as base64 ----------------
    student_photo_base64 = None
    try:
        # Adjust field name if your model uses another
        if student.passport:  # or student.photo, student.image, etc.
            with open(student.passport.path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode()
                # detect extension for MIME type
                ext = student.passport.name.split(".")[-1].lower()
                mime = "jpeg" if ext in ["jpg","jpeg"] else ext
                student_photo_base64 = f"data:image/{mime};base64,{encoded}"
    except Exception:
        student_photo_base64 = None

    context["student_photo_base64"] = student_photo_base64

    # Render PDF
    template = get_template("results/student_result_pdf.html")
    html = template.render(context)

    pdf_file = io.BytesIO()
    pisa_status = pisa.CreatePDF(io.BytesIO(html.encode("utf-8")), dest=pdf_file)

    if pisa_status.err:
        return HttpResponse("Error generating PDF", status=500)

    pdf_file.seek(0)
    filename = f"{student.user.get_full_name().replace(' ', '_')}_result_{term}_{selected_session}.pdf"

    response = HttpResponse(pdf_file.read(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response





# imports at top of views.py (add if not present)
import io
import base64
import qrcode
from django.db.models import Sum, F
from django.template.loader import get_template
from django.http import HttpResponse, Http404
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from xhtml2pdf import pisa
from django.conf import settings
from django.utils import timezone


# -----------------------
# cumulative builder
# -----------------------
from collections import defaultdict
from django.db.models import Sum, F
from django.utils import timezone
from .models import Score, ResultComment, ResultVerification, Psychomotor, Affective, grade_from_score_dynamic
 


from collections import defaultdict
from django.db.models import F, Sum
from django.utils import timezone
from students.models import PromotionHistory



def build_cumulative_result_context(student, session=None, shared_cache=None):
# ---------- USE SESSION_LIST ----------
    school = student.school
    # Use the setting for the student's class in the selected session
    
    if not session:
        raise ValueError("Session is required")

    session = str(session).strip()   # 🔑 IMPORTANT

    if session not in SESSION_LIST:
        raise ValueError(f"Invalid session: {session}")

    current_session = session
    if shared_cache is None:
        shared_cache = {}
    
    print("USING SESSION:", repr(current_session))


    terms = ["First", "Second", "Third"]
    TERM_MAP = {"First": "1", "Second": "2", "Third": "3"}

    subject_map = defaultdict(lambda: {
        "First": {"ca": 0, "exam": 0, "total": 0, "grade": "", "teacher": ""},
        "Second": {"ca": 0, "exam": 0, "total": 0, "grade": "", "teacher": ""},
        "Third": {"ca": 0, "exam": 0, "total": 0, "grade": "", "teacher": ""},
        "Average": 0,
        "AverageGrade": "",
    })

    overall_total = 0
    total_subject_count = 0
    psychomotor = {}
    affective = {}
    show_ca = False

    collected_comments = {
        "1": {"principal": "", "teacher": ""},
        "2": {"principal": "", "teacher": ""},
        "3": {"principal": "", "teacher": ""},
    }


    promotion_history = student.promotion_records.filter(
        session=current_session
    ).order_by('-promoted_on')

    has_any_scores = Score.objects.filter(
        student=student,
        session=current_session
    ).exists()

    if not has_any_scores:
        # Return EMPTY cumulative result
        return {
            "student": student,
            "school": student.school,
            "subjects": {},
            "terms": terms,
            "overall_total": 0,
            "avg_total": 0,
            "overall_avg_grade": "",
            "best_subject": None,
            "weak_subject": None,
            "position": None,
            "class_size": 0,
            "principal_comment": "",
            "teacher_comment": "",
            "qr_data_uri": None,
            "principal_signature_url": None,
            "student_photo_url": student.photo.url if student.photo else None,
            "school_logo_url": student.school.logo.url if student.school.logo else None,
            "date_issued": timezone.localdate(),
            "selected_session": current_session,
            "show_ca": False,
            "promotion_history": promotion_history,
            "exam_class": student.school_class,
            "is_cumulative": True,
            "show_position": True,
            "show_arm_position": True,
            "show_overall_position": False,
            "combined_position": None,
            "combined_class_size": 0,
            "show_combined_average": False,
            "combined_class_average": None,
        }

    # ---------- COLLECT TERM RESULTS ----------
    last_term_context = None
    exam_class = None
    class_size_at_session = 0
    position = None

    show_position = True
    show_arm_position = True
    show_overall_position = False
    show_combined_average = False

    combined_position = None
    combined_class_size = 0
    combined_class_average = None
    show_teacher_on_result = True
    grade_legend = []

    attendance_map = {
        "First": {"total": 0, "present": 0, "percent": 0},
        "Second": {"total": 0, "present": 0, "percent": 0},
        "Third": {"total": 0, "present": 0, "percent": 0},
    }

    attendance_overall_total = 0
    attendance_overall_present = 0

    for term in terms:
        term_code = TERM_MAP[term]

        term_context = build_student_result_context(
            student,
            term_code,
            current_session,
            None,
            shared_cache=shared_cache,
            include_qr=False,
            include_attendance=False,
            include_next_term=False,
        )

        attendance_qs = Attendance.objects.filter(
            student=student,
            session=current_session,
            term=term_code
        )

        total_days = attendance_qs.values("date").distinct().count()
        present_days = attendance_qs.filter(status="present").values("date").distinct().count()

        percent = 0
        if total_days > 0:
            percent = round((present_days / total_days) * 100, 1)

        attendance_map[term] = {
            "total": total_days,
            "present": present_days,
            "percent": percent,
        }


        attendance_overall_total += total_days
        attendance_overall_present += present_days

        attendance_overall_percent = 0
        if attendance_overall_total > 0:
            attendance_overall_percent = round(
                (attendance_overall_present / attendance_overall_total) * 100, 1
            )
        
        
        # ✅ THIS IS WHERE IT GOES
        if term_context.get("scores"):
            last_term_context = term_context
            exam_class = term_context["exam_class"]
            show_teacher_on_result = getattr(
                exam_class,
                "show_teacher_on_result",
                True
            )
            class_size_at_session = term_context["class_size"]
            position = term_context["position"]
            show_position = term_context.get("show_position", True)

  

                # Get the maximum CA and examination scores for THIS term.
        # Each term may have different score settings.
        ca_max = term_context.get("ca_max") or 0
        exam_max = term_context.get("exam_max") or 0

        total_max = ca_max + exam_max

        for s in term_context.get("scores", []):
            subj_name = s["subject"]

            ca_score = s.get("ca") or 0
            exam_score = s.get("exam") or 0
            total_score = s.get("total") or 0

            # Highlight scores below 50% of their respective maximums.
            ca_low = (
                ca_max > 0 and ca_score < (ca_max / 2)
            )

            exam_low = (
                exam_max > 0 and exam_score < (exam_max / 2)
            )

            total_low = (
                total_max > 0 and total_score < (total_max / 2)
            )

            subject_map[subj_name][term] = {
                "ca": ca_score,
                "exam": exam_score,
                "total": total_score,
                "grade": s["grade"],
                "teacher": s["teacher"],

                # Preserve the maximum scores for this term.
                "ca_max": ca_max,
                "exam_max": exam_max,

                # Precomputed highlighting flags.
                "ca_low": ca_low,
                "exam_low": exam_low,
                "total_low": total_low,
            }

            if ca_score > 0:
                show_ca = True

        overall_total += sum(s["total"] for s in term_context.get("scores", []))
        total_subject_count += len(term_context.get("scores", []))


        if term_context.get("psychomotor"):
            pm = term_context["psychomotor"]
            psychomotor = {
                "neatness": pm.get("neatness", 0),
                "agility": pm.get("agility", 0),
                "creativity": pm.get("creativity", 0),
                "sports": pm.get("sports", 0),
                "handwriting": pm.get("handwriting", 0),
            }


        if term_context.get("affective"):
            af = term_context["affective"]
            affective = {
                "punctuality": af.get("punctuality", 0),
                "cooperation": af.get("cooperation", 0),
                "behavior": af.get("behavior", 0),
                "attentiveness": af.get("attentiveness", 0),
                "perseverance": af.get("perseverance", 0),
            }


        collected_comments[term_code]["principal"] = term_context.get("principal_comment") or ""
        collected_comments[term_code]["teacher"] = term_context.get("teacher_comment") or ""

        

    # ---------- COMPUTE SUBJECT AVERAGES ----------
    for subj, data in subject_map.items():
        totals = [data[t]["total"] for t in terms if data[t]["total"] > 0]
        avg = sum(totals) / len(totals) if totals else 0
        data["Average"] = round(avg, 2)
        data["AverageGrade"] = grade_from_score_dynamic(avg, student.school)

    avg_total = overall_total / total_subject_count if total_subject_count else 0
    overall_avg_grade = grade_from_score_dynamic(avg_total, student.school)



    # -------------------------------------------------
    # CUMULATIVE ARM POSITION AND COMBINED POSITION
    # -------------------------------------------------

    if exam_class:

        combine_arms = getattr(
            exam_class,
            "combine_arms",
            False
        )

        show_arm_position = getattr(
            exam_class,
            "show_arm_position",
            True
        )

        show_overall_position = (
            combine_arms
            and getattr(
                exam_class,
                "show_overall_position",
                True
            )
        )

        show_combined_average = (
            combine_arms
            and getattr(
                exam_class,
                "show_combined_average",
                True
            )
        )

        base_class = get_class_arm_base(exam_class.name)

        # If the class name cannot be identified confidently,
        # do not combine it with another class.
        matching_arm_ids = [exam_class.id]

        if combine_arms and base_class:

            matching_arm_ids = [
                cls.id
                for cls in SchoolClass.objects.filter(
                    school=school
                ).only("id", "name")
                if get_class_arm_base(cls.name) == base_class
            ]

            if exam_class.id not in matching_arm_ids:
                matching_arm_ids.append(exam_class.id)

        # Cache cumulative rankings for this class group.
        cumulative_cache_key = (
            "cumulative_arm_rankings",
            school.id,
            exam_class.id,
            tuple(sorted(matching_arm_ids)),
            current_session,
            tuple(TERM_MAP.values()),
        )

        if cumulative_cache_key not in shared_cache:

            # Retrieve cumulative totals grouped by student
            # and class arm, using all three terms.
            cumulative_rows = list(
                Score.objects.filter(
                    session=current_session,
                    term__in=TERM_MAP.values(),
                    school_class_id__in=matching_arm_ids,
                )
                .values("student", "school_class")
                .annotate(
                    total=Sum(F("ca") + F("exam")),
                    subject_count=Count("id"),
                )
            )

            # Build cumulative totals for each student.
            student_totals = defaultdict(float)
            student_counts = defaultdict(int)

            arm_student_totals = defaultdict(float)
            arm_student_counts = defaultdict(int)

            for row in cumulative_rows:

                student_id = row["student"]
                arm_id = row["school_class"]

                row_total = row["total"] or 0
                row_count = row["subject_count"] or 0

                student_totals[student_id] += row_total
                student_counts[student_id] += row_count

                # Keep the student's own-arm totals separate.
                if arm_id == exam_class.id:
                    arm_student_totals[student_id] += row_total
                    arm_student_counts[student_id] += row_count

            # Calculate each student's cumulative average
            # across all matching arms.
            combined_averages = {
                student_id: (
                    student_totals[student_id] /
                    student_counts[student_id]
                )
                for student_id in student_totals
                if student_counts[student_id]
            }

            # Calculate each student's cumulative average
            # within their own arm.
            arm_averages = {
                student_id: (
                    arm_student_totals[student_id] /
                    arm_student_counts[student_id]
                )
                for student_id in arm_student_totals
                if arm_student_counts[student_id]
            }

            # Preserve sequential ranking behaviour:
            # students are ordered from highest average to lowest.
            arm_ranking = sorted(
                arm_averages.items(),
                key=lambda item: item[1],
                reverse=True
            )

            cumulative_arm_position_map = {
                student_id: index
                for index, (student_id, average) in enumerate(
                    arm_ranking,
                    start=1
                )
            }

            combined_ranking = sorted(
                combined_averages.items(),
                key=lambda item: item[1],
                reverse=True
            )

            cumulative_combined_position_map = {
                student_id: index
                for index, (student_id, average) in enumerate(
                    combined_ranking,
                    start=1
                )
            }

            # The combined class average is the average
            # of the individual cumulative student averages.
            combined_class_average = (
                sum(combined_averages.values()) /
                len(combined_averages)
                if combined_averages else 0
            )

            shared_cache[cumulative_cache_key] = {
                "arm_position_map": cumulative_arm_position_map,
                "arm_class_size": len(arm_averages),
                "combined_position_map": cumulative_combined_position_map,
                "combined_class_size": len(combined_averages),
                "combined_class_average": round(
                    combined_class_average, 2
                ),
            }

        cumulative_data = shared_cache[cumulative_cache_key]

        # Replace the previous Third Term position with
        # the actual cumulative position within the arm.
        position = cumulative_data[
            "arm_position_map"
        ].get(student.id)

        class_size_at_session = cumulative_data[
            "arm_class_size"
        ]

        # Combined position and average are displayed only
        # when the school's class-arm settings allow them.
        combined_position = (
            cumulative_data["combined_position_map"].get(student.id)
            if show_overall_position else None
        )

        combined_class_size = (
            cumulative_data["combined_class_size"]
            if show_overall_position else 0
        )

        combined_class_average = (
            cumulative_data["combined_class_average"]
            if show_combined_average else None
        )

    else:

        show_arm_position = True
        show_overall_position = False
        show_combined_average = False
        combined_position = None
        combined_class_size = 0
        combined_class_average = None

    # -------------------------------------------------
    # LOAD GRADE LEGEND FOR THE FINAL EXAMINATION CLASS
    # -------------------------------------------------

    if exam_class:
        grade_legend = GradeSetting.objects.filter(
            school=school,
            SchoolClass=exam_class
        ).order_by("-min_score")

    
    result_comment = ResultComment.objects.filter(
        student=student,
        term='CUMU',
        session=current_session
    ).first()

    final_grade = grade_from_score_dynamic(avg_total, school)

    comment_categories = {"A", "B", "C", "D", "F"}

# Use the actual grade if it is A, B, C, D or F.
# For custom grades such as A1, B2, B3 or C4,
# derive the comment category from the cumulative average.
    comment_category = (
        str(final_grade or "").strip().upper()
        if str(final_grade or "").strip().upper() in comment_categories
        else get_grade_letter(avg_total)
    )

    if not result_comment:

    # First cumulative result: generate comments.
        principal_comment = get_random_comment(
            school=school,
            student=student,
            grade=final_grade,
            term='CUMU',
            session=current_session,
            comment_type='principal',
            average=avg_total,
        )

        teacher_comment = get_random_comment(
            school=school,
            student=student,
            grade=final_grade,
            term='CUMU',
            session=current_session,
            comment_type='teacher',
            average=avg_total,
        )

        ResultComment.objects.create(
            student=student,
            school=school,
            term='CUMU',
            session=current_session,
            grade_band=comment_category,
            principal_comment=principal_comment,
            teacher_comment=teacher_comment,
            is_locked=False
        )

    elif result_comment.is_locked:

    # Never automatically change locked comments.
        principal_comment = result_comment.principal_comment
        teacher_comment = result_comment.teacher_comment

    else:

    # Detect old generic fallback comments.
        old_generic_comment = (
            (result_comment.principal_comment or "")
            .strip().lower().startswith("keep improving")
            or
            (result_comment.teacher_comment or "")
            .strip().lower().startswith("keep improving")
        )

        if (
            result_comment.grade_band != comment_category
            or old_generic_comment
        ):

        # Generate new comments if the category changes
        # or an old generic fallback comment is present.
            principal_comment = get_random_comment(
                school=school,
                student=student,
                grade=final_grade,
                term='CUMU',
                session=current_session,
                comment_type='principal',
                average=avg_total,
            )

            teacher_comment = get_random_comment(
                school=school,
                student=student,
                grade=final_grade,
                term='CUMU',
                session=current_session,
                comment_type='teacher',
                average=avg_total,
            )

            result_comment.grade_band = comment_category
            result_comment.principal_comment = principal_comment
            result_comment.teacher_comment = teacher_comment

            result_comment.save(update_fields=[
                'grade_band',
                'principal_comment',
                'teacher_comment'
            ])

        else:

        # Same category: retain the existing personalised comments.
            principal_comment = result_comment.principal_comment
            teacher_comment = result_comment.teacher_comment

        # Backfill older records without changing their comments.
            if not result_comment.grade_band:
                result_comment.grade_band = comment_category
                result_comment.save(update_fields=['grade_band'])




    # ---------- BEST / WEAK SUBJECT ----------
    subject_averages = {k: v["Average"] for k, v in subject_map.items() if v["Average"] > 0}
    best_subject = max(subject_averages, key=subject_averages.get) if subject_averages else None
    weak_subject = min(subject_averages, key=subject_averages.get) if subject_averages else None

    


    
    next_term_begins = get_next_term_begins(
        school=school,
        session=session
    )

    # ---------- COMMENTS ----------
    

    # ---------- QR VERIFICATION ----------
    # Safely get a verification object
    verification_obj = ResultVerification.objects.filter(student=student).first()
    if not verification_obj:
         verification_obj = ResultVerification.objects.create(student=student, valid=True)

    # Build URL for cumulative QR code
    base = getattr(settings, "SITE_URL", "https://techcenter-p2au.onrender.com")
    verify_url = (
        f"{base}/results/verify/{student.admission_no}/"
        f"?token={verification_obj.verification_token}"
        f"&view=cumulative"
        f"&session={current_session}"
    )

    import urllib.parse
    encoded_url = urllib.parse.quote(verify_url, safe=':/?&=')

    # Generate the QR code
    qr_data_uri = _generate_qr_data_uri(verify_url, box_size=6)


    # ---------- MEDIA ----------
    school = student.school
    principal_signature_url = school.principal_signature.url if school and school.principal_signature else None
    student_photo_url = student.photo.url if student.photo else None
    school_logo_url = school.logo.url if school and school.logo else None

    colspan_terms = 4 * len(terms)

    sorted_subject_map = dict(
        sorted(
            subject_map.items(),
            key=lambda item: item[0].casefold()
        )
    )

    # ---------- RETURN CONTEXT ----------
    return {
        "student": student,
        "school": school,
        "subjects": sorted_subject_map,
        "terms": terms,
        "next_term_begins": next_term_begins,
        "psychomotor": psychomotor,
        "affective": affective,
        "overall_total": overall_total,
        "avg_total": avg_total,
        "overall_avg_grade": overall_avg_grade,
        "best_subject": best_subject,
        "weak_subject": weak_subject,
                
        "position": position,
        "class_size": class_size_at_session,
        "show_position": show_position,
        "show_arm_position": show_arm_position,

        # Cumulative position across matching arms
        "show_overall_position": show_overall_position,
        "combined_position": combined_position,
        "combined_class_size": combined_class_size,

        # Average across all matching arms
        "show_combined_average": show_combined_average,
        "combined_class_average": combined_class_average,
        "principal_comment": principal_comment,
        "teacher_comment": teacher_comment,
        "qr_data_uri": qr_data_uri,
        "principal_signature_url": principal_signature_url,
        "student_photo_url": student_photo_url,
        "school_logo_url": school_logo_url,
        "date_issued": timezone.localdate(),
        "colspan_terms": colspan_terms,
        "selected_session":current_session,
        "show_ca": show_ca,
        "promotion_history": promotion_history,
        "exam_class": exam_class,
        "show_teacher_on_result": show_teacher_on_result,
        "is_cumulative": True, 
        "attendance_map": attendance_map,
        "attendance_overall_total": attendance_overall_total,
        "attendance_overall_present": attendance_overall_present,
        "attendance_overall_percent": attendance_overall_percent,
        "grade_legend": grade_legend,
    }





@login_required
def student_cumulative_result(request, student_id=None):
    user = request.user

    # ---------- DETERMINE STUDENT BASED ON ROLE ----------
    if student_id:
        # Admins can specify student_id to view any student's cumulative result
        if not (user.is_schooladmin or user.is_superadmin):
            return render(request, "results/student_result_error.html", {
                "message": "You are not allowed to view this result."
            })
        student = get_object_or_404(Student, id=student_id)
    else:
        # For students, get their own profile
        student = getattr(user, "student_profile", None)
        if not student:
            raise Http404("Student profile not found.")

    # ---------- BACKEND BLOCK ENFORCEMENT ----------
    if getattr(student, "is_result_blocked", False):
        return render(request, "results/result_blocked.html", {
            "student": student,
            "reason": student.block_reason or "Your cumulative result access has been restricted."
        })

    # ---------- SESSION HANDLING ----------
    system = SystemSetting.objects.first()
    current_session = system.current_session if system else None
    selected_session = request.GET.get("session") or current_session
    if selected_session not in SESSION_LIST:
        selected_session = current_session

    # ---------- BUILD CONTEXT ----------
    context = build_cumulative_result_context(student, selected_session)
    context.update({
        "session": selected_session,
        "terms": ['First', 'Second', 'Third'],
        "available_sessions": SESSION_LIST,  # for dropdown selection in template
    })

    return render(request, "results/student_cumulative_result.html", context)






from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.template.loader import get_template
from xhtml2pdf import pisa
import io
from django.core.files.storage import default_storage
import base64
from django.shortcuts import render





def _get_image_base64(file_field):
    """Convert ImageField to base64 for xhtml2pdf."""
    if not file_field:
        return None
    try:
        if default_storage.exists(file_field.name):
            with default_storage.open(file_field.name, "rb") as f:
                data = f.read()
            return "data:image/png;base64," + base64.b64encode(data).decode()
        return None
    except Exception:
        return None

@portal_required("results")
@login_required
def student_cumulative_result_download(request):
    user = request.user
    student = getattr(user, "student_profile", None)
    if not student:
        raise Http404("Student profile not found.")

    # ---------- BACKEND BLOCK ENFORCEMENT ----------
    if getattr(student, "is_result_blocked", False):
        return render(request, "results/result_blocked.html", {
            "student": student,
            "reason": student.block_reason or "Your cumulative result access has been restricted."
        })
    # -----------------------------------------------

    # ---------- SESSION HANDLING ----------
    system = SystemSetting.objects.first()
    current_session = system.current_session if system else None
    selected_session = request.GET.get("session") or current_session
    if selected_session not in SESSION_LIST:
        selected_session = current_session

    # ---------- BUILD CONTEXT ----------
    context = build_cumulative_result_context(student, selected_session)

    # Convert images to base64 for PDF
    context.update({
        "school_logo_base64": _get_image_base64(student.school.logo) if student.school else None,
        "student_photo_base64": _get_image_base64(student.photo),
        "principal_signature_base64": _get_image_base64(student.school.principal_signature) if student.school else None,
        "session": selected_session,
    })

    # ---------- RENDER PDF ----------
    template = get_template("results/student_cumulative_result_pdf.html")
    html = template.render(context)

    pdf_file = io.BytesIO()
    pisa_status = pisa.CreatePDF(io.BytesIO(html.encode("utf-8")), dest=pdf_file, encoding='utf-8')
    if pisa_status.err:
        return HttpResponse("Error generating PDF", status=500)

    pdf_file.seek(0)
    filename = f"{student.user.get_full_name().replace(' ','_')}_cumulative_result_{selected_session}.pdf"

    response = HttpResponse(pdf_file.read(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response

from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render

@login_required
def generate_class_results(request, school_id):
    school = get_object_or_404(School, id=school_id)
    classes = SchoolClass.objects.filter(school=school)

    if request.method == "POST":
        class_id = request.POST["class_id"]
        term = request.POST["term"]
        session = request.POST["session"]
        result_type = request.POST.get("type", "term")  # term | cumulative

        # 🔹 Build base URL for view_class_results
        url = reverse(
            "results:view_class_results",
            kwargs={"school_id": school.id, "class_id": class_id}
        )

        # 🔹 Append query parameters (safe for strings like '2025/2026')
        from urllib.parse import urlencode

        query_params = urlencode({
            "term": term,
            "session": session,
            "type": result_type
        })

        return redirect(f"{url}?{query_params}")

    return render(request, "results/generate_class_results.html", {
        "school": school,
        "classes": classes,
        "sessions": SESSION_LIST,
    })

@login_required
def view_class_results(request, school_id, class_id):
    school = get_object_or_404(School, id=school_id)
    school_class = get_object_or_404(SchoolClass, id=class_id, school=school)

    # 🔹 Get query params
    term = request.GET.get("term")
    session = request.GET.get("session")
    result_type = request.GET.get("type", "term")

    # 🔹 Validate params
    if not session or session not in SESSION_LIST:
        raise Http404("Invalid session")

    if result_type not in ("term", "cumulative"):
        raise Http404("Invalid result type")

    if result_type == "term" and (not term or term not in ("1", "2", "3")):
        raise Http404("Invalid term")

    students = Student.objects.filter(
        school=school,
        school_class=school_class
    )

    results = []

    for student in students:
        try:
            if result_type == "cumulative":
                context = build_cumulative_result_context(student, session)
            else:
                context = build_student_result_context(
                    student=student,
                    term=term,
                    session=session,
                    exam_class=school_class
                )
        except Exception:
            # 🔹 Skip student if profile not found
            continue

        results.append(context)

    if not results:
        raise Http404("No student results found for this class/session/term.")

    return render(request, "results/class_results.html", {
        "school": school,
        "school_class": school_class,
        "results": results,
        "term": term,
        "session": session,
        "result_type": result_type,
    })


@login_required
def download_class_results_pdf(request, school_id, class_id):
    school = get_object_or_404(School, id=school_id)
    school_class = get_object_or_404(SchoolClass, id=class_id, school=school)

    term = request.GET.get("term")
    session = request.GET.get("session")
    result_type = request.GET.get("type", "term")

    students = Student.objects.filter(
        school=school,
        school_class=school_class
    ).select_related("user")

    results = []

    for student in students:
        if result_type == "cumulative":
            ctx = build_cumulative_result_context(student, session)
        else:
            ctx = build_student_result_context(student, term, session, school_class)

        results.append(ctx)

    # sort + position (important for PDF too)
    results.sort(key=lambda x: x.get("overall_total", 0), reverse=True)
    for i, r in enumerate(results, 1):
        r["position"] = i
        r["class_size"] = len(results)

    template = (
        "results/bulk_cumulative_pdf.html"
        if result_type == "cumulative"
        else "results/bulk_term_pdf.html"
    )

    return render_to_pdf(
        template,
        {
            "school": school,
            "school_class": school_class,
            "results": results,
            "term": term,
            "session": session,
        }
    )

@login_required
def download_student_result_pdf(request, student_id):
    student = get_object_or_404(Student, id=student_id)
    school = student.school

    term = request.GET.get("term")
    session = request.GET.get("session")

    # determine exam class correctly
    promotion = (
        PromotionHistory.objects
        .filter(student=student, session__lte=session)
        .order_by("-promoted_on")
        .first()
    )
    exam_class = promotion.old_class if promotion else student.school_class

    ctx = build_student_result_context(student, term, session, exam_class)

    return render_to_pdf(
        "results/single_term_pdf.html",
        {
            "school": school,
            "result": ctx,
            "term": term,
            "session": session,
        }
    )


from results.utils import SESSION_LIST
@login_required
def class_result_list(request, school_id, class_id):
    school = request.user.school

    if school.id != school_id:
        raise Http404("Unauthorized access")

    school_class = get_object_or_404(
        SchoolClass,
        id=class_id,
        school=school
    )

    # ============================
    # REQUIRED QUERY PARAMS
    # ============================
    session = request.GET.get("session")
    term = request.GET.get("term")
    result_type = request.GET.get("type", "term")  # term | cumulative

    # 🔒 STRICT VALIDATION
    if not session or session not in SESSION_LIST:
        raise Http404("Invalid session")

    if result_type not in ("term", "cumulative"):
        raise Http404("Invalid result type")

    if result_type == "term":
        if not term or term not in ("1", "2", "3"):
            raise Http404("Invalid term")

    # ============================
    # STUDENTS
    # ============================
    students = Student.objects.filter(
        school=school,
        school_class=school_class
    ).select_related("user")

    results = []

    # ============================
    # TERM RESULT
    # ============================
    if result_type == "term":
        for student in students:
            ctx = build_student_result_context(
                student=student,
                term=term,
                session=session,
                exam_class=school_class
            )
            results.append(ctx)

    # ============================
    # CUMULATIVE RESULT
    # ============================
    else:
        TERM_ORDER = ["1", "2", "3"]

        for student in students:
            cumulative_total = 0
            cumulative_scores = []
            next_term_begins = None

            for t in TERM_ORDER:
                ctx = build_student_result_context(
                    student=student,
                    term=t,
                    session=session,
                    exam_class=school_class
                )

                cumulative_total += ctx.get("overall_total", 0)
                cumulative_scores.extend(ctx.get("scores", []))

                if not next_term_begins and ctx.get("next_term_begins"):
                    next_term_begins = ctx["next_term_begins"]

            avg = (
                cumulative_total / len(cumulative_scores)
                if cumulative_scores else 0
            )

            results.append({
                "student": student,
                "overall_total": cumulative_total,
                "avg": avg,
                "scores": cumulative_scores,
                "next_term_begins": next_term_begins,
            })

    # ============================
    # SORT & POSITION
    # ============================
    results.sort(key=lambda x: x["overall_total"], reverse=True)

    for index, r in enumerate(results, start=1):
        r["position"] = index
        r["class_size"] = len(results)

    # ============================
    # CONTEXT
    # ============================
    context = {
        "school": school,
        "school_class": school_class,
        "results": results,
        "session": session,
        "term": term,
        "SESSION_LIST": SESSION_LIST,
        "result_type": result_type,

    }

    return render(
        request,
        "results/class_results.html",
        context
    )







@login_required
def class_results_overview(request, school_id):
    school = request.user.school
    if school.id != school_id:
        raise Http404("Unauthorized")

    # 🔹 Pull from query params (same as result page)
    session = request.GET.get("session")
    term = request.GET.get("term")
    result_type = request.GET.get("type", "term")  # term | cumulative

    # 🔹 Do NOT enforce here (overview only)
    classes = SchoolClass.objects.filter(
        school=school
    ).order_by("name")

    context = {
        "school": school,
        "classes": classes,
        "SESSION_LIST": SESSION_LIST,
        "selected_session": session,
        "selected_term": term,
        "result_type": result_type,
    }
    return render(
        request,
        "results/class_results_overview.html",
        context
    )


@login_required
def bulk_class_results_view(request, school_id, class_id):

    user = request.user

    if not (
        user.is_superadmin
        or (
            user.is_schooladmin
            and user.school_id == school_id
        )
    ):
        raise Http404("Not allowed")

    school = get_object_or_404(School, id=school_id)

    selected_class = get_object_or_404(
        SchoolClass,
        id=class_id,
        school=school
    )

    session = request.GET.get("session")
    term = request.GET.get("term")

    if not session or not term:
        raise Http404("Session or term missing")

    # Load students and related users/classes together.
    students = list(
        Student.objects.filter(
            school=school,
            school_class=selected_class
        ).select_related(
            "user",
            "school_class"
        )
    )

    results = []
    shared_cache = {}

    # Fallback legend if the class has no students.
    grade_legend = GradeSetting.objects.filter(
        school=school,
        SchoolClass=selected_class
    ).order_by("-min_score")

    for student in students:

        ctx = build_student_result_context(
            student,
            term,
            session,
            student.school_class,
            shared_cache=shared_cache
        )

        ctx["term"] = term
        ctx["session"] = session

        # Preserve the original outer grade-legend behaviour:
        # use the legend belonging to the last processed student.
        grade_legend = ctx["grade_legend"]

        results.append(ctx)

    # Preserve the original bulk ranking behaviour.
    # Sort students by overall performance for display.
# Do not overwrite the arm position calculated by
# build_student_result_context().
    results.sort(
        key=lambda x: x.get("overall_total", 0),
        reverse=True
    )

    return render(
        request,
        "results/bulk_result.html",
        {
            "school": school,
            "results": results,
            "result_type": "term",
            "grade_legend": grade_legend,
        }
    )




from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import Http404

@login_required
def download_student_result_pdf(request, student_id):
    """
    Generates PDF of a single student's result.
    Accessible by:
      - The student themselves
      - School admins (schooladmin) of the same school
      - Superadmins
    """

    user = request.user
    student = get_object_or_404(Student, id=student_id)

    # ---------------- Permission Check ----------------
    if user.is_student_user and student.user != user:
        raise Http404("Not allowed to view this result.")

    if user.is_schooladmin and user.school != student.school:
        raise Http404("Not allowed to view this result.")

    if not (user.is_student_user or user.is_schooladmin or user.is_superadmin):
        raise Http404("Not allowed to view this result.")

    # ---------------- Get Query Params ----------------
    session = request.GET.get("session")
    term = request.GET.get("term")
    result_type = request.GET.get("type", "term")  # term | cumulative

    # ---------------- Build Context ----------------
    if result_type == "cumulative":
        context = build_cumulative_result_context(student, session)
    else:
        if not term:
            raise Http404("Term not specified.")

        # Determine the class for the term
        promotion = (
            PromotionHistory.objects
            .filter(student=student, session__lte=session)
            .order_by("-promoted_on")
            .first()
        )
        exam_class = promotion.old_class if promotion else student.school_class

        context = build_student_result_context(
            student=student,
            term=term,
            session=session,
            exam_class=exam_class
        )

    context.update({
        "term": term,
        "session": session,
    })

    # ---------------- Generate PDF ----------------
    return render_to_pdf(
        "results/class_results_pdf.html",
        context
    )


@login_required
def bulk_class_select_view(request, school_id):
    school = get_object_or_404(School, id=school_id)

    if not request.user.is_schooladmin or request.user.school != school:
        raise Http404("Unauthorized")

    classes = school.classes.all()

    system = SystemSetting.objects.first()
    current_session = system.current_session if system else None

    # ✅ USE SESSION_LIST DIRECTLY
    sessions = SESSION_LIST

    context = {
        "school": school,
        "classes": classes,
        "sessions": sessions,        # ✅ FULL SESSION LIST
        "current_session": current_session,
    }

    return render(request, "results/bulk_class_select.html", context)





@login_required
def bulk_class_cumulative_results_view(request, school_id, class_id):
    school = get_object_or_404(School, id=school_id)
    selected_class = get_object_or_404(SchoolClass, id=class_id, school=school)

    session = request.GET.get("session")
    if not session:
        raise Http404("Session required")

    students = Student.objects.filter(school=school).select_related("user")
    system = SystemSetting.objects.first()
    current_session = system.current_session if system else None

    grade_legend = GradeSetting.objects.filter(
        school=school,
        SchoolClass=selected_class
    ).order_by("-min_score")

    results = []

    # Reuse class-level data across all students.
    shared_cache = {}

    for student in students:
        # 🔹 Find class the student was in during this session
        # First, check if there is a promotion in this session
        promotion = PromotionHistory.objects.filter(student=student, session=session).first()

        if promotion:
            # Student was promoted this session, so historical class = old_class
            exam_class = promotion.old_class
        else:
            # No promotion in this session
            if session == current_session:  # current session
                exam_class = student.school_class
            else:
                # Previous session without promotion → get last promotion before this session
                last_promotion = (
                    PromotionHistory.objects
                    .filter(student=student, session__lt=session)
                    .order_by('-session')
                    .first()
                )
                exam_class = last_promotion.new_class if last_promotion else student.school_class

        
        # Skip students with no class, or students not in the selected class.
        if not exam_class or exam_class.id != selected_class.id:
            continue

    # Build cumulative result context as before
        ctx = build_cumulative_result_context(
            student,
            session,
            shared_cache=shared_cache
        )

    # Ensure exam_class in context matches historical/current class
        ctx["exam_class"] = exam_class

        attendance_map = {
            "First": {"total": 0, "present": 0, "percent": 0},
            "Second": {"total": 0, "present": 0, "percent": 0},
            "Third": {"total": 0, "present": 0, "percent": 0},
        }

        attendance_overall_total = 0
        attendance_overall_present = 0

        for term in ["First", "Second", "Third"]:
            terms = ["First", "Second", "Third"]

            TERM_MAP = {
                "First": "1",
                "Second": "2",
                "Third": "3",
            }
            term_code = TERM_MAP[term]

            qs = Attendance.objects.filter(
                student=student,
                session=session,
                term=term_code
            )

            total = qs.count()
            present = qs.filter(status="present").count()

            percent = round((present / total) * 100, 1) if total else 0

            attendance_map[term] = {
                "total": total,
                "present": present,
                "percent": percent
            }

            attendance_overall_total += total
            attendance_overall_present += present

        attendance_overall_percent = round(
            (attendance_overall_present / attendance_overall_total) * 100, 1
        ) if attendance_overall_total else 0


        ctx["attendance_map"] = attendance_map
        ctx["attendance_overall_total"] = attendance_overall_total
        ctx["attendance_overall_present"] = attendance_overall_present
        ctx["attendance_overall_percent"] = attendance_overall_percent

        

        results.append(ctx)


    # SORT BY PERFORMANCE FOR DISPLAY
# Preserve the positions calculated by build_cumulative_result_context().
    results.sort(
        key=lambda x: x.get("overall_total", 0),
        reverse=True
    )

    return render(request, "results/bulk_cumulative_result.html", {
        "school": school,
        "results": results,
        "session": session,
        "result_type": "cumulative",
        "grade_legend":grade_legend,
    })





@login_required
def student_cumulative_result_pdf(request, student_id):
    student = get_object_or_404(Student, id=student_id)
    school = student.school

    session = request.GET.get("session")
    if not session:
        raise Http404("Session required")

    ctx = build_cumulative_result_context(student, session)

    return render(
        request,
        "results/bulk_cumulative_result.html",
        {
            "school": school,
            "results": [ctx],  # MUST be list
            "session": session,
            "result_type": "cumulative",
        }
    )



@login_required
def bulk_class_students_view(request, school_id, class_id):
    user = request.user

    if not (
        user.is_superadmin
        or (
            user.is_schooladmin
            and user.school_id == school_id
        )
    ):
        raise Http404("Not allowed")

    school = get_object_or_404(School, id=school_id)

    selected_class = get_object_or_404(
        SchoolClass,
        id=class_id,
        school=school
    )

    session = request.GET.get("session")
    term = request.GET.get("term")
    result_type = request.GET.get("type", "term")

    if not session or session not in SESSION_LIST:
        raise Http404("Invalid session")

    if result_type not in ("term", "cumulative"):
        raise Http404("Invalid result type")

    if result_type == "term":
        if not term or term not in ("1", "2", "3"):
            raise Http404("Invalid term")

        # Term results follow the same class filtering
        # as your existing bulk term results view.
        students = Student.objects.filter(
            school=school,
            school_class=selected_class
        ).select_related(
            "user",
            "school_class"
        ).order_by("user__first_name", "user__last_name")

    else:
        # Cumulative results must use the class the student
        # belonged to during the selected academic session.
        system = SystemSetting.objects.first()
        current_session = (
            system.current_session if system else None
        )

        all_students = list(
            Student.objects.filter(
                school=school
            ).select_related(
                "user",
                "school_class"
            ).order_by(
                "user__first_name",
                "user__last_name"
            )
        )

        student_ids = [s.id for s in all_students]

        exact_promotions = PromotionHistory.objects.filter(
            student_id__in=student_ids,
            session=session
        ).select_related(
            "old_class",
            "new_class"
        ).order_by("student_id", "pk")

        previous_promotions = PromotionHistory.objects.filter(
            student_id__in=student_ids,
            session__lt=session
        ).select_related(
            "old_class",
            "new_class"
        ).order_by("student_id", "-session")

        exact_map = {}
        for promotion in exact_promotions:
            exact_map.setdefault(
                promotion.student_id,
                promotion
            )

        previous_map = {}
        for promotion in previous_promotions:
            previous_map.setdefault(
                promotion.student_id,
                promotion
            )

        students = []

        for student in all_students:
            promotion = exact_map.get(student.id)

            if promotion:
                exam_class = promotion.old_class

            elif session == current_session:
                exam_class = student.school_class

            else:
                last_promotion = previous_map.get(student.id)

                exam_class = (
                    last_promotion.new_class
                    if last_promotion
                    else student.school_class
                )

            if exam_class and exam_class.id == selected_class.id:
                students.append(student)

    return render(
        request,
        "results/bulk_class_students.html",
        {
            "school": school,
            "school_class": selected_class,
            "students": students,
            "session": session,
            "term": term,
            "result_type": result_type,
        }
    )


@login_required
def bulk_individual_result_view(request, school_id, class_id, student_id):
    user = request.user

    if not (
        user.is_superadmin
        or (
            user.is_schooladmin
            and user.school_id == school_id
        )
    ):
        raise Http404("Not allowed")

    school = get_object_or_404(School, id=school_id)

    selected_class = get_object_or_404(
        SchoolClass,
        id=class_id,
        school=school
    )

    student = get_object_or_404(
        Student.objects.select_related(
            "user",
            "school_class"
        ),
        id=student_id,
        school=school
    )

    session = request.GET.get("session")
    term = request.GET.get("term")
    result_type = request.GET.get("type", "term")

    if not session or session not in SESSION_LIST:
        raise Http404("Invalid session")

    if result_type not in ("term", "cumulative"):
        raise Http404("Invalid result type")

    if result_type == "term":

        if not term or term not in ("1", "2", "3"):
            raise Http404("Invalid term")

        # Confirm that the student belongs to this class.
        if student.school_class_id != selected_class.id:
            raise Http404("Student does not belong to this class.")

        context = build_student_result_context(
            student=student,
            term=term,
            session=session,
            exam_class=selected_class
        )

        context["term"] = term
        context["session"] = session

        return render(
            request,
            "results/bulk_result.html",
            {
                "school": school,
                "results": [context],
                "result_type": "term",
                "grade_legend": context.get("grade_legend"),
                "selected_student": student,
                "school_class": selected_class,
                "session": session,
                "term": term,
            }
        )

    # Cumulative result: determine the student's historical class.
    system = SystemSetting.objects.first()
    current_session = (
        system.current_session if system else None
    )

    promotion = PromotionHistory.objects.filter(
        student=student,
        session=session
    ).first()

    if promotion:
        exam_class = promotion.old_class

    elif session == current_session:
        exam_class = student.school_class

    else:
        last_promotion = (
            PromotionHistory.objects
            .filter(
                student=student,
                session__lt=session
            )
            .order_by("-session")
            .first()
        )

        exam_class = (
            last_promotion.new_class
            if last_promotion
            else student.school_class
        )

    if not exam_class or exam_class.id != selected_class.id:
        raise Http404("Student does not belong to this class for that session.")

    context = build_cumulative_result_context(
        student,
        session
    )

    context["exam_class"] = exam_class

    return render(
        request,
        "results/bulk_cumulative_result.html",
        {
            "school": school,
            "results": [context],
            "session": session,
            "result_type": "cumulative",
            "grade_legend": GradeSetting.objects.filter(
                school=school,
                SchoolClass=selected_class
            ).order_by("-min_score"),
            "selected_student": student,
            "school_class": selected_class,
        }
    )



def _require_transcript_admin(request):
    """
    Transcripts are restricted to school admins and superadmins.
    """
    user = request.user

    if not (user.is_schooladmin or user.is_superadmin):
        raise Http404("Transcript not found.")


def _build_student_transcript_context(student):
    """
    Builds a student's complete transcript from all available
    academic sessions.

    No new report records are stored.
    """

    available_sessions = set(
        Score.objects.filter(student=student)
        .values_list("session", flat=True)
        .distinct()
    )

    # Preserve the ordering defined in SESSION_LIST.
    sessions = [
        str(session)
        for session in SESSION_LIST
        if str(session) in available_sessions
    ]

    shared_cache = {}
    session_results = []

    for session in sessions:
        result_context = build_cumulative_result_context(
            student,
            session=session,
            shared_cache=shared_cache,
        )

        session_results.append({
            "session": session,
            "result": result_context,
        })

    return {
        "student": student,
        "school": student.school,
        "session_results": session_results,
        "total_sessions": len(session_results),
    }


@login_required
def transcript_student_list(request):
    _require_transcript_admin(request)

    students = Student.objects.select_related(
        "user",
        "school",
        "school_class",
    )

    if not request.user.is_superadmin:
        students = students.filter(
            school_id=request.user.school_id
        )

    students = students.order_by(
        "user__first_name",
        "user__last_name",
    )

    return render(
        request,
        "results/transcript_student_list.html",
        {
            "students": students,
        },
    )


@login_required
def student_transcript_view(request, student_id):
    _require_transcript_admin(request)

    student = get_object_or_404(
        Student.objects.select_related(
            "user",
            "school",
            "school_class",
        ),
        pk=student_id,
    )

    # A school admin must not access another school's student.
    if not request.user.is_superadmin:
        if student.school_id != request.user.school_id:
            raise Http404("Transcript not found.")

    context = _build_student_transcript_context(student)

    return render(
        request,
        "results/student_transcript.html",
        context,
    )


@login_required
def student_transcript_pdf(request, student_id):
    _require_transcript_admin(request)

    student = get_object_or_404(
        Student.objects.select_related(
            "user",
            "school",
            "school_class",
        ),
        pk=student_id,
    )

    if not request.user.is_superadmin:
        if student.school_id != request.user.school_id:
            raise Http404("Transcript not found.")

    context = _build_student_transcript_context(student)

    template = get_template(
        "results/student_transcript_pdf.html"
    )

    html = template.render(context)

    response = HttpResponse(
        content_type="application/pdf"
    )

    response["Content-Disposition"] = (
        f'inline; filename="transcript_{student.pk}.pdf"'
    )

    pdf_status = pisa.CreatePDF(
        html,
        dest=response,
    )

    if pdf_status.err:
        return HttpResponse(
            "An error occurred while generating the transcript PDF.",
            status=500,
        )

    return response    



from collections import defaultdict
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.contrib.auth.decorators import login_required



@login_required
def class_broadsheet_view(request, school_id, class_id):

    user = request.user

    # -----------------------------------------
    # SCHOOL ACCESS
    # -----------------------------------------
    if not (
        user.is_superadmin
        or (
            user.is_schooladmin
            and user.school_id == school_id
        )
        or (
            user.is_teacher
            and user.school_id == school_id
        )
    ):
        raise Http404("Not allowed")

    school = get_object_or_404(School, id=school_id)

    selected_class = get_object_or_404(
        SchoolClass,
        id=class_id,
        school=school
    )

    # -----------------------------------------
    # TEACHER CLASS ASSIGNMENT
    # -----------------------------------------
    if user.is_teacher:
        assigned = ClassSubjectTeacher.objects.filter(
            school_class=selected_class,
            teacher__user=user
        ).exists()

        if not assigned:
            raise Http404("Not allowed")

    # -----------------------------------------
    # SESSION AND TERM
    # -----------------------------------------
    session = request.GET.get("session")
    term = request.GET.get("term")

    if not session or session not in SESSION_LIST:
        raise Http404("Invalid session")

    if term not in ("1", "2", "3"):
        raise Http404("Invalid term")

    # -----------------------------------------
    # GET SUBJECTS FOR THIS CLASS
    # Include assigned subjects and subjects
    # already having score records.
    # -----------------------------------------
    subjects_map = {}

    class_subjects = ClassSubjectTeacher.objects.filter(
        school_class=selected_class
    ).select_related("subject")

    for assignment in class_subjects:
        subjects_map[assignment.subject_id] = assignment.subject.name

    score_qs = Score.objects.filter(
        school=school,
        school_class=selected_class,
        session=session,
        term=term
    ).select_related(
        "student",
        "student__user",
        "subject"
    )

    score_student_ids = list(
        score_qs.values_list(
            "student_id",
            flat=True
        ).distinct()
    )

    for subject_id, subject_name in score_qs.values_list(
        "subject_id",
        "subject__name"
    ).distinct():
        subjects_map[subject_id] = subject_name

    subjects = [
        {
            "id": subject_id,
            "name": subject_name
        }
        for subject_id, subject_name in sorted(
            subjects_map.items(),
            key=lambda item: item[1].lower()
        )
    ]

    # -----------------------------------------
    # STUDENTS
    # Include current class students and students
    # with historical scores in this class.
    # -----------------------------------------
    students = Student.objects.filter(
        school=school
    ).filter(
        Q(school_class=selected_class)
        | Q(id__in=score_student_ids)
    ).select_related(
        "user",
        "school_class"
    ).distinct().order_by(
        "user__first_name",
        "user__last_name"
    )

    # -----------------------------------------
    # LOAD ALL SCORES
    # -----------------------------------------
    score_map = defaultdict(dict)

    for score in score_qs:
        score_map[score.student_id][score.subject_id] = {
            "ca": score.ca or 0,
            "exam": score.exam or 0,
            "total": (score.ca or 0) + (score.exam or 0),
        }

    # -----------------------------------------
    # GRADE SETTINGS
    # -----------------------------------------
    grade_settings = list(
        GradeSetting.objects.filter(
            school=school,
            SchoolClass=selected_class
        ).order_by("-min_score")
    )

    def get_broadsheet_grade(score):
        for setting in grade_settings:
            if (
                setting.min_score is not None
                and setting.min_score <= score
            ):
                return setting.grade

        return "F"

    # -----------------------------------------
    # ACCUMULATE SUBJECT TOTALS
    # FOR CLASS AVERAGES
    # -----------------------------------------
    subject_totals = defaultdict(lambda: {
        "ca": 0,
        "exam": 0,
        "total": 0,
        "count": 0,
    })

    # -----------------------------------------
    # BUILD STUDENT ROWS
    # -----------------------------------------
    results = []

    for student in students:

        student_scores = score_map.get(student.id, {})

        subject_results = {}
        overall_total = 0
        subject_count = 0

        for subject in subjects:

            subject_score = student_scores.get(subject["id"])

            if subject_score is None:
                subject_results[subject["id"]] = {
                    "ca": None,
                    "exam": None,
                    "total": None,
                    "grade": "-"
                }
                continue

            total = subject_score["total"]

            # Accumulate scores for subject class averages.
            subject_totals[subject["id"]]["ca"] += subject_score["ca"]
            subject_totals[subject["id"]]["exam"] += subject_score["exam"]
            subject_totals[subject["id"]]["total"] += total
            subject_totals[subject["id"]]["count"] += 1

            subject_results[subject["id"]] = {
                **subject_score,
                "grade": get_broadsheet_grade(total)
            }

            overall_total += total
            subject_count += 1

        average = (
            overall_total / subject_count
            if subject_count else 0
        )

        results.append({
            "student": student,
            "subject_results": subject_results,
            "overall_total": overall_total,
            "average": round(average, 2),
            "grade": get_broadsheet_grade(average),
            "has_scores": bool(subject_count),
        })

    # -----------------------------------------
    # RANK STUDENTS
    # -----------------------------------------
    results.sort(
        key=lambda row: row["overall_total"],
        reverse=True
    )

    for index, row in enumerate(results, start=1):
        row["position"] = index

    # -----------------------------------------
    # CALCULATE SUBJECT CLASS AVERAGES
    # -----------------------------------------
    class_averages = {}

    for subject in subjects:
        subject_id = subject["id"]
        data = subject_totals[subject_id]
        count = data["count"]

        class_averages[subject_id] = {
            "ca": round(data["ca"] / count, 2) if count else None,
            "exam": round(data["exam"] / count, 2) if count else None,
            "total": round(data["total"] / count, 2) if count else None,
        }

    # -----------------------------------------
    # CALCULATE OVERALL CLASS AVERAGES
    # Exclude students without recorded scores.
    # -----------------------------------------
    students_with_scores = [
        row for row in results if row["has_scores"]
    ]

    class_average_total = (
        round(
            sum(row["overall_total"] for row in students_with_scores)
            / len(students_with_scores),
            2
        )
        if students_with_scores else 0
    )

    class_average_average = (
        round(
            sum(row["average"] for row in students_with_scores)
            / len(students_with_scores),
            2
        )
        if students_with_scores else 0
    )

    # -----------------------------------------
    # RENDER BROADSHEET
    # -----------------------------------------
    return render(
        request,
        "results/class_broadsheet.html",
        {
            "school": school,
            "school_class": selected_class,
            "subjects": subjects,
            "results": results,
            "session": session,
            "term": term,
            "class_averages": class_averages,
            "class_average_total": class_average_total,
            "class_average_average": class_average_average,
        }
    )



@login_required
def broadsheet_class_selection_view(request, school_id):

    user = request.user

    # -----------------------------------------
    # SCHOOL ACCESS
    # -----------------------------------------
    if not (
        user.is_superadmin
        or (
            user.is_schooladmin
            and user.school_id == school_id
        )
        or (
            user.is_teacher
            and user.school_id == school_id
        )
    ):
        raise Http404("Not allowed")

    school = get_object_or_404(School, id=school_id)

    # -----------------------------------------
    # GET AVAILABLE CLASSES
    # -----------------------------------------
    if user.is_teacher:
        classes = SchoolClass.objects.filter(
            school=school,
            subject_teachers__teacher__user=user
        ).distinct().order_by("name")

    else:
        classes = SchoolClass.objects.filter(
            school=school
        ).order_by("name")

    # -----------------------------------------
    # HANDLE CLASS, SESSION AND TERM SELECTION
    # -----------------------------------------
    if request.method == "POST":

        class_id = request.POST.get("class_id")
        session = request.POST.get("session")
        term = request.POST.get("term")

        if not class_id or not session or not term:
            messages.error(
                request,
                "Please select a class, session and term."
            )
        elif session not in SESSION_LIST:
            messages.error(request, "Invalid academic session.")
        elif term not in ("1", "2", "3"):
            messages.error(request, "Invalid term.")
        else:
            selected_class = classes.filter(id=class_id).first()

            if not selected_class:
                raise Http404("Class not found or access denied.")

            url = reverse(
                "results:class_broadsheet",
                kwargs={
                    "school_id": school.id,
                    "class_id": selected_class.id,
                }
            )

            return redirect(
                f"{url}?{urlencode({'session': session, 'term': term})}"
            )

    return render(
        request,
        "results/broadsheet_class_selection.html",
        {
            "school": school,
            "classes": classes,
            "sessions": SESSION_LIST,
        }
    )    
