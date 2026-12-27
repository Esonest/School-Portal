from django import forms
from students.models import Student
from accounts.models import User
from results.utils import generate_unique_username
from ckeditor_uploader.widgets import CKEditorUploadingWidget
import secrets
import re

from django.db.models import Max


tailwind_input = "w-full px-3 py-2 border border-gray-300 rounded-lg shadow-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
tailwind_select = "w-full px-3 py-2 border border-gray-300 rounded-lg shadow-sm bg-white focus:ring-2 focus:ring-blue-500"
tailwind_file = "block w-full text-sm text-gray-700 border border-gray-300 rounded-lg cursor-pointer bg-gray-50"




MAX_STUDENT_PHOTO_SIZE = 1 * 1024 * 1024  # 1 MB


def validate_student_photo_size(uploaded_file):
    if uploaded_file and uploaded_file.size > MAX_STUDENT_PHOTO_SIZE:
        raise forms.ValidationError(
            "Photo size must not exceed 1 MB. "
            "Please resize or compress the image and try again."
        )

def generate_student_credentials(
    school,
    reserved_admissions=None,
    reserved_usernames=None
):
    if reserved_admissions is None:
        reserved_admissions = set()

    if reserved_usernames is None:
        reserved_usernames = set()

    prefix = (school.admission_prefix or "").strip().upper()

    if not prefix:
        prefix = "".join(
            word[0] for word in school.name.split() if word
        ).upper()[:5]

    prefix = re.sub(r"[^A-Z0-9]", "", prefix) or "STU"

    # Load existing database values once per batch.
    if not reserved_admissions:

        reserved_admissions.update(
            Student.objects.filter(
                admission_no__startswith=prefix
            ).values_list("admission_no", flat=True)
        )

    if not reserved_usernames:

        reserved_usernames.update(
            User.objects.filter(
                username__startswith=prefix
            ).values_list("username", flat=True)
        )

    highest = 0

    for number in reserved_admissions:

        match = re.fullmatch(
            re.escape(prefix) + r"(\d+)",
            str(number)
        )

        if match:
            highest = max(highest, int(match.group(1)))

    # Find the next available number without repeated DB queries.
    while True:

        highest += 1
        admission_no = f"{prefix}{highest:04d}"

        if (
            admission_no not in reserved_admissions
            and admission_no not in reserved_usernames
        ):
            break

    reserved_admissions.add(admission_no)
    reserved_usernames.add(admission_no)

    return {
        "admission_no": admission_no,
        "username": admission_no,
        "password": str(secrets.randbelow(90000) + 10000),
    }


class StudentCreateForm(forms.ModelForm):
    # User fields
    first_name = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={"class": tailwind_input, "placeholder": "First name"})
    )
    last_name = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={"class": tailwind_input, "placeholder": "Last name"})
    )
    username = forms.CharField(
        required=False,  # optional, will auto-generate if empty
        widget=forms.TextInput(attrs={"class": tailwind_input, "placeholder": "Username"})
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={"class": tailwind_input, "placeholder": "Email"})
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            "class": f"{tailwind_input} password-field",
            "placeholder": "Password",
            "id": "password_input",
        })
    )

    class Meta:
        model = Student
        fields = [
            "admission_no",
            "school_class",
            "dob",
            "gender",
            "photo",
            "parent_name",
            "parent_email",
            "parent_phone",
            "parent_whatsapp_opt_in",
            "parent_sms_opt_in",
            "student_email",
        ]
        widgets = {
            "admission_no": forms.TextInput(attrs={"class": tailwind_input}),
            "school_class": forms.Select(attrs={"class": tailwind_select}),
            "dob": forms.DateInput(attrs={"type": "date", "class": tailwind_input}),
            "gender": forms.Select(attrs={"class": tailwind_select}),
            "photo": forms.FileInput(attrs={"class": tailwind_file}),
            "parent_name": forms.TextInput(attrs={
                "class": tailwind_input,
                "placeholder": "Parent Name"
            }),

            "parent_email": forms.EmailInput(attrs={
                "class": tailwind_input,
                "placeholder": "Parent Email"
            }),

            "parent_phone": forms.TextInput(attrs={
                "class": tailwind_input,
                "placeholder": "Parent Phone"
            }),

            "parent_whatsapp_opt_in": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 accent-green-600"
            }),

            "parent_sms_opt_in": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 accent-blue-600"
            }),

            "student_email": forms.EmailInput(attrs={
                "class": tailwind_input,
                "placeholder": "Student Email"
            }),
        }

    def __init__(self, *args, **kwargs):
        self.school = kwargs.pop("school", None)
        super().__init__(*args, **kwargs)

        if self.school:
            self.fields["school_class"].queryset = (
                self.fields["school_class"].queryset.filter(
                    school=self.school
                )
            )

            if not self.is_bound and not self.instance.pk:
                credentials = generate_student_credentials(self.school)

                self.fields["admission_no"].initial = credentials["admission_no"]
                self.fields["username"].initial = credentials["username"]
                self.fields["password"].initial = credentials["password"]

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")

        # Validate only a newly uploaded photo.
        uploaded_photo = self.files.get(self.add_prefix("photo"))

        if uploaded_photo:
            validate_student_photo_size(uploaded_photo)

        return photo            

    def save(self, commit=True):
        data = self.cleaned_data
        username = data.get("username") or generate_unique_username(
            data["first_name"]
        )

        # Create User
        user = User.objects.create_user(
            username=username,
            first_name=data["first_name"],
            last_name=data["last_name"],
            email=data["email"],
            password=data["password"],
            role="student",
            is_student=True,
            school=self.school,
        )

    # Create Student
        student = super().save(commit=False)
        student.user = user
        student.school = self.school

    # Student fields
        student.parent_name = data["parent_name"]
        student.parent_email = data["parent_email"]
        student.parent_phone = data["parent_phone"]
        student.student_email = data["student_email"]

        if commit:
            user.save()
            student.save()
            self.save_m2m()

        return student



class StudentUpdateForm(forms.ModelForm):
    username = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={"class": tailwind_input, "placeholder": "Username"})
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"class": tailwind_input, "placeholder": "Email"})
    )
    password = forms.CharField(
        required=False,  # leave blank to keep existing password
        widget=forms.PasswordInput(attrs={
            "class": f"{tailwind_input} password-field",
            "placeholder": "Leave blank to remain unchanged",
            "id": "password_input",
        })
    )
    first_name = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={"class": tailwind_input, "placeholder": "First name"})
    )
    last_name = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={"class": tailwind_input, "placeholder": "Last name"})
    )

    class Meta:
        model = Student
        fields = [
            "username",
            "email",
            "password",
            "first_name",
            "last_name",
            "admission_no",
            "school_class",
            "is_active",
            "dob",
            "gender",
            "photo",
            "parent_name",
            "parent_email",
            "parent_phone",
            "parent_whatsapp_opt_in",
            "parent_sms_opt_in",
            "student_email",
        ]
        widgets = {
            "admission_no": forms.TextInput(attrs={"class": tailwind_input}),
            "school_class": forms.Select(attrs={"class": tailwind_select}),
            "dob": forms.DateInput(attrs={"type": "date", "class": tailwind_input}),
            "gender": forms.Select(attrs={"class": tailwind_select}),
            "photo": forms.FileInput(attrs={"class": tailwind_file}),
            "parent_name": forms.TextInput(attrs={
                "class": tailwind_input,
                "placeholder": "Parent Name"
            }),

            "parent_email": forms.EmailInput(attrs={
                "class": tailwind_input,
                "placeholder": "Parent Email"
            }),

            "parent_phone": forms.TextInput(attrs={
                "class": tailwind_input,
                "placeholder": "Parent Phone"
            }),
            
            "parent_whatsapp_opt_in": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 accent-green-600"
            }),

            "parent_sms_opt_in": forms.CheckboxInput(attrs={
                "class": "w-5 h-5 accent-blue-600"
            }),
            
            "student_email": forms.EmailInput(attrs={
                "class": tailwind_input,
                "placeholder": "Student Email"
            }),

        }

    def __init__(self, *args, **kwargs):
        self.school = kwargs.pop("school", None)
        super().__init__(*args, **kwargs)

        if self.school:
            self.fields["school_class"].queryset = self.fields["school_class"].queryset.filter(school=self.school)

        if self.instance and self.instance.user:

    # USER fields
            self.fields["username"].initial = self.instance.user.username
            self.fields["email"].initial = self.instance.user.email
            self.fields["first_name"].initial = self.instance.user.first_name
            self.fields["last_name"].initial = self.instance.user.last_name

    # STUDENT fields (FIXED)
            self.fields["parent_name"].initial = self.instance.parent_name
            self.fields["parent_phone"].initial = self.instance.parent_phone
            self.fields["parent_email"].initial = self.instance.parent_email
            self.fields["student_email"].initial = self.instance.student_email

        if self.instance:
            self.fields["is_active"].initial = self.instance.is_active 


    def clean_photo(self):
        photo = self.cleaned_data.get("photo")

        # Validate only a newly uploaded photo.
        uploaded_photo = self.files.get(self.add_prefix("photo"))

        if uploaded_photo:
            validate_student_photo_size(uploaded_photo)

        return photo               

    def save(self, commit=True):
        student = super().save(commit=False)
        user = student.user

    # USER
        user.username = self.cleaned_data["username"]
        user.email = self.cleaned_data["email"]
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]

        password = self.cleaned_data.get("password")
        if password:
            user.set_password(password)

    # STUDENT (FIXED)
        student.parent_name = self.cleaned_data["parent_name"]
        student.parent_phone = self.cleaned_data["parent_phone"]
        student.parent_email = self.cleaned_data["parent_email"]
        student.student_email = self.cleaned_data["student_email"]

        student.is_active = self.cleaned_data["is_active"]

        if commit:
            user.save()
            student.save()
            self.save_m2m()

        return student





from django import forms
from cbt.models import CBTExam, CBTQuestion, Subject, QuestionBank
from results.utils import SESSION_LIST


class CBTExamForm(forms.ModelForm):
    session = forms.ChoiceField(
        choices=[(s, s) for s in SESSION_LIST],
        required=True
    )

    class Meta:
        model = CBTExam
        fields = [
            'title',
            'exam_type',
            'subject',
            'session',
            'term',
            'school_class',
            'start_time',
            'end_time',
            'duration_minutes',
            'pass_mark',
            'active',
            'allow_calculator',
        ]
        widgets = {
            'start_time': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
            'end_time': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        # ---------- GLOBAL TAILWIND STYLING ----------
        for name, field in self.fields.items():
            # Checkbox styling (allow_calculator)
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.update({
                    "class": "h-5 w-5 text-indigo-600 border-gray-300 rounded focus:ring-indigo-500"
                })

            # Normal inputs
            else:
                field.widget.attrs.update({
                    "class": (
                        "w-full border-gray-300 rounded px-3 py-2 text-slate-800 "
                        "placeholder-slate-400 focus:outline-none focus:ring-2 "
                        "focus:ring-indigo-500 transition"
                    )
                })
        # ---------- SCHOOL FILTERING ----------
        if user:
            if getattr(user, 'is_superadmin', False):
                # Superadmin: all subjects/classes
                self.fields['subject'].queryset = Subject.objects.all()
                self.fields['school_class'].queryset = SchoolClass.objects.all()
            else:
                # School admin: only subjects/classes in their school
                school = getattr(user.school_admin_profile, "school", None)
                if school:
                    self.fields['subject'].queryset = Subject.objects.filter(school=school)
                    self.fields['school_class'].queryset = SchoolClass.objects.filter(school=school)




class CBTQuestionForm(forms.ModelForm):
    text = forms.CharField(
            required=False,
            widget=CKEditorUploadingWidget(config_name='full_features')
        )
     
    class Meta:
        model = CBTQuestion
        fields = [
            'text',
            'equation',
            'diagram',

            'option_a', 'option_a_equation', 'option_a_diagram',
            'option_b', 'option_b_equation', 'option_b_diagram',
            'option_c', 'option_c_equation', 'option_c_diagram',
            'option_d', 'option_d_equation', 'option_d_diagram',

            'correct_option',
            'marks'
        ]

        widgets = {
            'equation': forms.HiddenInput(),
            'option_a_equation': forms.HiddenInput(),
            'option_b_equation': forms.HiddenInput(),
            'option_c_equation': forms.HiddenInput(),
            'option_d_equation': forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # allow empty forms (formset behavior)
        for field in self.fields.values():
            field.required = False



from results.utils import SESSION_LIST
from students.models import SchoolClass
from django.forms import modelformset_factory, BaseModelFormSet
from django.forms import BaseModelFormSet




class QuestionBankForm(forms.ModelForm):
    text = forms.CharField(
        required=False,
        widget=CKEditorUploadingWidget(config_name='full_features')
    )

    equation = forms.CharField(
        required=False,
        widget=forms.HiddenInput()
    )

    diagram = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={
            "class": "w-full border rounded-lg px-3 py-2"
        })
    )

    option_a = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "w-full border rounded-lg px-3 py-2"}))
    option_b = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "w-full border rounded-lg px-3 py-2"}))
    option_c = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "w-full border rounded-lg px-3 py-2"}))
    option_d = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "w-full border rounded-lg px-3 py-2"}))

    option_a_equation = forms.CharField(required=False, widget=forms.HiddenInput())
    option_b_equation = forms.CharField(required=False, widget=forms.HiddenInput())
    option_c_equation = forms.CharField(required=False, widget=forms.HiddenInput())
    option_d_equation = forms.CharField(required=False, widget=forms.HiddenInput())

    option_a_diagram = forms.ImageField(required=False)
    option_b_diagram = forms.ImageField(required=False)
    option_c_diagram = forms.ImageField(required=False)
    option_d_diagram = forms.ImageField(required=False)

    correct_option = forms.ChoiceField(
        required=False,
        choices=[('A', 'A'), ('B', 'B'), ('C', 'C'), ('D', 'D')],
        widget=forms.Select(attrs={"class": "w-full border rounded-lg px-3 py-2"})
    )

    marks = forms.IntegerField(
        required=False,
        widget=forms.NumberInput(attrs={"class": "w-full border rounded-lg px-3 py-2"})
    )

    class Meta:
        model = QuestionBank
        fields = [
            "text",
            "equation",
            "diagram", 

            "option_a", "option_a_equation", "option_a_diagram",
            "option_b", "option_b_equation", "option_b_diagram",
            "option_c", "option_c_equation", "option_c_diagram",
            "option_d", "option_d_equation", "option_d_diagram",

            "correct_option",
            "marks",
        ]

    def has_changed(self):
        if not self.is_bound:
            return False

        text = self.data.get(f"{self.prefix}-text", "").strip()
        equation = self.data.get(f"{self.prefix}-equation", "").strip()
        diagram = self.files.get(f"{self.prefix}-diagram")

        options_filled = any([
            self.data.get(f"{self.prefix}-option_a", "").strip(),
            self.data.get(f"{self.prefix}-option_b", "").strip(),
            self.data.get(f"{self.prefix}-option_c", "").strip(),
            self.data.get(f"{self.prefix}-option_d", "").strip(),
            self.data.get(f"{self.prefix}-option_a_equation", "").strip(),
            self.data.get(f"{self.prefix}-option_b_equation", "").strip(),
            self.data.get(f"{self.prefix}-option_c_equation", "").strip(),
            self.data.get(f"{self.prefix}-option_d_equation", "").strip(),
            self.files.get(f"{self.prefix}-option_a_diagram"),
            self.files.get(f"{self.prefix}-option_b_diagram"),
            self.files.get(f"{self.prefix}-option_c_diagram"),
            self.files.get(f"{self.prefix}-option_d_diagram"),
        ])

        return bool(text or equation or diagram or options_filled)

    

from django.forms import BaseModelFormSet


class BaseQuestionFormSet(BaseModelFormSet):
    """
    Custom formset for QuestionBank.
    Accepts a `user` keyword safely but does not touch `subject`.
    """

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)





QuestionFormSet = modelformset_factory(
    QuestionBank,
    form=QuestionBankForm,
    formset=BaseQuestionFormSet,
    extra=10,
    can_delete=True
)






from django import forms
from notes.models import LessonNote, NoteCategory, SchoolClass

class LessonNoteForm(forms.ModelForm):
    class Meta:
        model = LessonNote
        fields = ['title', 'subject', 'category', 'content', 'session', 'term', 'file', 'visibility', 'classes']
        widgets = {
            'content': forms.Textarea(attrs={'rows':4, 'class':'border p-2 w-full'}),
            'classes': forms.SelectMultiple(attrs={'class':'border p-2 w-full'}),
            'term': forms.Select(attrs={'class':'border p-2 w-full'}),
            'visibility': forms.Select(attrs={'class':'border p-2 w-full'}),
        }


from django import forms
from accounts.models import User, Teacher
from students.models import SchoolClass
from django import forms
from django.core.exceptions import ValidationError
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model

User = get_user_model()


from django import forms
from django.contrib.auth import get_user_model
from django.db import transaction

from django import forms
from django.contrib.auth import get_user_model
from django.db import transaction
from accounts.models import School

User = get_user_model()


class TeacherForm(forms.ModelForm):

    # ----------------------------
    # USER FIELDS
    # ----------------------------

    username = forms.CharField()

    first_name = forms.CharField(
        required=False
    )

    last_name = forms.CharField(
        required=False
    )

    email = forms.EmailField(
        required=False
    )

    phone = forms.CharField(
        required=False
    )

    address = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 2
            }
        )
    )

    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput,
        help_text="Leave blank to keep current password"
    )


    class Meta:

        model = Teacher

        fields = [
            "staff_id",
            "school",
            "classes",
            "subjects",
        ]


    def __init__(self, *args, **kwargs):

        self.is_edit = kwargs.pop(
            "is_edit",
            False
        )

        self.school = kwargs.pop(
            "school",
            None
        )

        # NEW:
        # True only when teacher edits own profile
        self.teacher_self_edit = kwargs.pop(
            "teacher_self_edit",
            False
        )


        super().__init__(
            *args,
            **kwargs
        )


        # ----------------------------
        # SCHOOL FILTERING
        # ----------------------------

        if self.school:

            self.fields["school"].queryset = (
                School.objects.filter(
                    id=self.school.id
                )
            )


            self.fields["classes"].queryset = (
                SchoolClass.objects.filter(
                    school=self.school
                )
            )


            self.fields["subjects"].queryset = (
                Subject.objects.filter(
                    school=self.school
                )
            )


            self.fields["school"].initial = self.school



        # ----------------------------
        # TEACHER PROFILE EDIT MODE
        # ----------------------------

        if self.teacher_self_edit:


            # Teacher cannot modify these

            for field in [
                "staff_id",
                "school",
                "classes",
                "subjects",
            ]:

                if field in self.fields:

                    self.fields[field].disabled = True



        # ----------------------------
        # LOAD USER DATA
        # ----------------------------

        if self.is_edit and self.instance.pk:


            user = self.instance.user


            self.fields["username"].initial = (
                user.username
            )


            self.fields["first_name"].initial = (
                user.first_name
            )


            self.fields["last_name"].initial = (
                user.last_name
            )


            self.fields["email"].initial = (
                user.email
            )


            self.fields["phone"].initial = (
                getattr(
                    user,
                    "phone",
                    ""
                )
            )


            self.fields["address"].initial = (
                getattr(
                    user,
                    "address",
                    ""
                )
            )


            self.fields["password"].required = False


        else:

            self.fields["password"].required = True



    @transaction.atomic
    def save(self, commit=True):


        teacher = super().save(
            commit=False
        )


        # ----------------------------
        # UPDATE USER
        # ----------------------------

        if self.is_edit:


            user = teacher.user


            user.username = (
                self.cleaned_data["username"]
            )


            user.first_name = (
                self.cleaned_data.get(
                    "first_name",
                    ""
                )
            )


            user.last_name = (
                self.cleaned_data.get(
                    "last_name",
                    ""
                )
            )


            user.email = (
                self.cleaned_data.get(
                    "email",
                    ""
                )
            )


            user.phone = (
                self.cleaned_data.get(
                    "phone",
                    ""
                )
            )


            user.address = (
                self.cleaned_data.get(
                    "address",
                    ""
                )
            )


            user.school = self.school



            password = (
                self.cleaned_data.get(
                    "password"
                )
            )


            if password:

                user.set_password(
                    password
                )


            user.save()



        # ----------------------------
        # CREATE USER
        # ----------------------------

        else:


            user = User.objects.create_user(

                username=self.cleaned_data["username"],

                password=self.cleaned_data["password"],

                first_name=self.cleaned_data.get(
                    "first_name",
                    ""
                ),

                last_name=self.cleaned_data.get(
                    "last_name",
                    ""
                ),

                email=self.cleaned_data.get(
                    "email",
                    ""
                ),

            )


            user.phone = self.cleaned_data.get(
                "phone",
                ""
            )


            user.address = self.cleaned_data.get(
                "address",
                ""
            )


            user.role = "teacher"

            user.is_teacher = True

            user.school = self.school


            user.save()


            teacher.user = user



        teacher.school = self.school



        if commit:

            teacher.save()


            # IMPORTANT
            # Only admin can update assignments

            if not self.teacher_self_edit:

                self.save_m2m()



        return teacher










from results.models import Score

class ScoreForm(forms.ModelForm):
    class Meta:
        model = Score
        fields = ['ca', 'exam']
        widgets = {
            'ca': forms.NumberInput(attrs={'class': 'border rounded px-2 py-1 w-24'}),
            'exam': forms.NumberInput(attrs={'class': 'border rounded px-2 py-1 w-24'}),
        }

    def __init__(self, *args, **kwargs):
        show_ca = kwargs.pop("show_ca", True)
        super().__init__(*args, **kwargs)

        if not show_ca:
            self.fields.pop("ca", None)    # 💥 remove CA dynamically


from results.models import ClassSubjectTeacher, Subject


TAILWIND_INPUT = "w-full border border-gray-300 rounded px-3 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-400"

class ClassSubjectTeacherForm(forms.ModelForm):
    school_classes = forms.ModelMultipleChoiceField(
        queryset=SchoolClass.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Classes"
    )

    subjects = forms.ModelMultipleChoiceField(
        queryset=Subject.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Subjects"
    )

    class_teacher = forms.ModelChoiceField(
        queryset=Teacher.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": TAILWIND_INPUT}),
        label="Class Teacher"
    )

    teacher = forms.ModelChoiceField(
        queryset=Teacher.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": TAILWIND_INPUT}),
        label="Subject Teacher"
    )

    class Meta:
        model = ClassSubjectTeacher
        fields = []

    def __init__(self, *args, **kwargs):
        school = kwargs.pop("school", None)
        super().__init__(*args, **kwargs)

        if school:
            self.fields["school_classes"].queryset = (
                SchoolClass.objects
                .filter(school=school)
                .order_by("name")
            )

            self.fields["subjects"].queryset = (
                Subject.objects
                .filter(school=school)
                .order_by("name")
            )

            teachers = Teacher.objects.filter(
                school=school
            ).select_related(
                "user"
            ).order_by(
                "user__first_name",
                "user__last_name"
            )

            self.fields["teacher"].queryset = teachers
            self.fields["class_teacher"].queryset = teachers

    def clean(self):
        cleaned_data = super().clean()

        selected_classes = cleaned_data.get("school_classes")
        selected_subjects = cleaned_data.get("subjects")
        subject_teacher = cleaned_data.get("teacher")
        class_teacher = cleaned_data.get("class_teacher")

        if not selected_classes:
            raise forms.ValidationError(
                "Please select at least one class."
            )

        if not subject_teacher and not class_teacher:
            raise forms.ValidationError(
                "Please select a Subject Teacher or a Class Teacher."
            )

        if subject_teacher and not selected_subjects:
            raise forms.ValidationError(
                "Please select at least one subject when assigning a Subject Teacher."
            )

        return cleaned_data




# school_admin/forms.py

from django import forms
from django.contrib.auth import get_user_model
from finance.models import SchoolAccountant

TAILWIND_INPUT = "w-full border-gray-300 rounded px-3 py-2"

User = get_user_model()

class AccountantUserForm(forms.ModelForm):
    password1 = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": TAILWIND_INPUT})
    )
    password2 = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": TAILWIND_INPUT})
    )
    role = forms.CharField(
        widget=forms.HiddenInput(),  # hide role field from form
        initial="accountant"         # force role to accountant
    )

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "phone", "role"]
        widgets = {
            "username": forms.TextInput(attrs={"class": TAILWIND_INPUT}),
            "first_name": forms.TextInput(attrs={"class": TAILWIND_INPUT}),
            "last_name": forms.TextInput(attrs={"class": TAILWIND_INPUT}),
            "email": forms.EmailInput(attrs={"class": TAILWIND_INPUT}),
            "phone": forms.TextInput(attrs={"class": TAILWIND_INPUT}),
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password1") != cleaned.get("password2"):
            self.add_error("password2", "Passwords do not match")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        user.role = "accountant"  # ensure role is accountant
        if commit:
            user.save()
        return user


class SchoolAccountantForm(forms.ModelForm):
    """
    Handles SchoolAccountant-specific fields only.
    """
    class Meta:
        model = SchoolAccountant
        fields = ["staff_id", "is_active"]
        widgets = {
            "staff_id": forms.TextInput(attrs={"class": TAILWIND_INPUT}),
            "is_active": forms.CheckboxInput(),
        }

    def save(self, commit=True):
        accountant = super().save(commit=False)
        if commit:
            accountant.save()
        return accountant

