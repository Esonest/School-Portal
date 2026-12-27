# finance/models.py
from django.db import models
from django.conf import settings
from django.utils import timezone
from accounts.models import School
import uuid
from django.db.models import Sum
from decimal import Decimal
from django.core.exceptions import ValidationError
import uuid


User = settings.AUTH_USER_MODEL


class SchoolAccountant(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="accountant_profile"
    )
    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name="accountants"
    )
    staff_id = models.CharField(max_length=30, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.school.name}"


from django.db import models
from django.conf import settings
from accounts.models import School
from results.utils import SESSION_LIST, SESSION_CHOICES
from results.models import Score
from students.models import SchoolClass

class SchoolTransaction(models.Model):
    school = models.ForeignKey(
        School, 
        on_delete=models.CASCADE, 
        related_name='transactions'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='transactions'
    )
    
    TRANSACTION_TYPE_CHOICES = [
        ('income', 'Income'),
        ('expense', 'Expense'),
    ]
    transaction_type = models.CharField(max_length=50, choices=TRANSACTION_TYPE_CHOICES)
    title = models.CharField(max_length=255,default='')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField()
    description = models.TextField(blank=True)

    # New fields for term and session
    session = models.CharField(max_length=150,default='', choices=[(s, s) for s in SESSION_LIST])
    term = models.CharField(max_length=10, default='', choices=Score.TERM_CHOICES)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"{self.title} ({self.transaction_type}) - {self.amount}"


from students.models import Student
from django.conf import settings


class Invoice(models.Model):
    school = models.ForeignKey(School, on_delete=models.CASCADE)
    student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoices"
    )
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE)

    title = models.CharField(max_length=255)
    total_amount = models.DecimalField(max_digits=20, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=20, decimal_places=2, default=0)

    is_admission_fee = models.BooleanField(
        default=False
    )

    admission_application = models.ForeignKey(
        "tis_website.AdmissionApplication",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="admission_invoice"
    )
    

    session = models.CharField(max_length=150)
    term = models.CharField(max_length=10, choices=Score.TERM_CHOICES)
    due_date = models.DateField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("student", "session", "term", "title")

    @property
    def outstanding(self):
        """
        Amount still unpaid on this invoice.
        """
        return self.total_amount - self.amount_paid

    def recalc_amount_paid(self):
        """
        Recalculate the total amount paid based **only on approved payments**.
        Voided or reversed payments are ignored.
        Prevents overpaying beyond total_amount.
        """
        approved_total = self.payments.filter(status="approved").aggregate(
            total=Sum("amount")
        )["total"] or 0

        # HARD CAP: never exceed total_amount
        self.amount_paid = min(approved_total, self.total_amount)

        # Use super().save() to avoid recursion if Payment.save calls this
        super().save(update_fields=["amount_paid"])

    @property
    def status(self):
        """
        Invoice payment status.
        """
        if self.amount_paid == 0:
            return "UNPAID"
        elif self.amount_paid < self.total_amount:
            return "PARTIAL"
        return "PAID"

    def save(self, *args, **kwargs):
        """
        Ensure invoice class matches student class if not set.
        """
        if not self.school_class and self.student:
            self.school_class = self.student.school_class
        super().save(*args, **kwargs)

    def __str__(self):

        if self.student:
            name = str(self.student)

        elif self.admission_application:
            name = self.admission_application.student_name
   
        else:
            name = "Unknown"

        return f"{name} - {self.title} ({self.session} T{self.term})"


    


class PaystackTransaction(models.Model):
    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name="paystack_transactions",
        null=True,
    )
    invoice = models.ForeignKey(
        "Invoice",
        on_delete=models.CASCADE,
        related_name="transactions"
    )
    paystack_reference = models.CharField(max_length=255, unique=True)
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    status = models.CharField(
        max_length=50,
        choices=[
            ('pending', 'Pending'),
            ('success', 'Success'),
            ('failed', 'Failed')
        ],
        default='pending'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["status"]),  # faster admin filtering
        ]

    def __str__(self):
        return f"{self.invoice} - ₦{self.amount} [{self.status}]"




from django.db import models
from django.conf import settings
from django.utils import timezone

class Payment(models.Model):
    PAYMENT_METHODS = (
        ("cash", "Cash"),
        ("bank", "Bank Transfer"),
        ("pos", "POS"),
        ("online", "Online"),
    )

    # -----------------------------
    # Core Relationships
    # -----------------------------
    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name="payments",
        db_index=True
    )

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name="payments",
        db_index=True
    )

    student = models.ForeignKey(
        Student,  
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="payments"
    )

    school_class = models.ForeignKey(
        SchoolClass,  # adjust import path
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="payments"
    )

    term = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Academic term for this payment"
    )

    session = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Academic session for this payment"
        
    )


    # -----------------------------
    # Payment Details
    # -----------------------------
    amount = models.DecimalField(
        max_digits=20,
        decimal_places=2
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHODS
    )

    reference = models.CharField(
        max_length=100,
        unique=True,
        blank=True,
        help_text="Gateway reference or internal transaction ID"
    )

    payment_date = models.DateTimeField(
        default=timezone.now,
        db_index=True
    )

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_payments"
    )

    status = models.CharField(
        max_length=20,
        choices=(
            ("approved", "Approved"),
            ("voided", "Voided"),
            ("reversed", "Reversed"),
        ),
        default="approved",
        help_text="Current status of the payment"
    )


    metadata = models.JSONField(
        null=True,
        blank=True,
        help_text="Raw gateway metadata (Paystack, Moniepoint, etc.)"
    )
    
    def clean(self):
        """
        Enforce immutability rules.
        """
        if not self.pk:
            return

        old = Payment.objects.get(pk=self.pk)

        # 🔒 Online (Paystack) payments are immutable once approved
        if (
            old.payment_method == "online"
            and old.status == "approved"
            and self.status != "approved"
        ):
            raise ValidationError(
                "Online (Paystack) payments cannot be modified or voided."
            )

    def save(self, *args, **kwargs):

    # Capture previous status BEFORE saving
        old_status = None

        if self.pk:
            old_status = (
                Payment.objects
                .filter(pk=self.pk)
                .values_list("status", flat=True)
                .first()
            )

    # -----------------------------
    # Auto-normalize from invoice
    # -----------------------------
        if self.invoice:
            self.student = self.invoice.student
            self.school_class = self.invoice.school_class
            self.term = self.invoice.term
            self.session = self.invoice.session
            self.school = self.invoice.school

    # -----------------------------
    # Generate manual reference
    # -----------------------------
        if not self.reference:
            self.reference = (
                f"MAN-{uuid.uuid4().hex[:12].upper()}"
            )

    # -----------------------------
    # Run validations
    # -----------------------------
        self.full_clean()

    # -----------------------------
    # Save payment
    # -----------------------------
        super().save(*args, **kwargs)

    # -----------------------------
    # Recalculate invoice
    # -----------------------------
        if self.invoice:
            self.invoice.recalc_amount_paid()

    # -----------------------------
    # Meta & Indexes
    # -----------------------------
    class Meta:
        ordering = ["-payment_date"]
        indexes = [
            models.Index(fields=["reference"]),
            models.Index(fields=["school", "payment_method"]),
            models.Index(fields=["invoice", "payment_date"]),
            models.Index(fields=["student", "term", "session"]),
        ]

    # -----------------------------
    # Properties
    # -----------------------------
    @property
    def paystack_receipt_url(self):
        """
        Returns Paystack receipt URL if this payment was made online
        and a successful Paystack transaction exists.
        """
        if self.payment_method != "online":
            return None

        tx = (
            self.invoice.transactions
            .filter(status="success")
            .order_by("-created_at")
            .first()
        )

        if tx and tx.paystack_reference:
            return f"https://dashboard.paystack.com/receipts/{tx.paystack_reference}"

        return None

    def __str__(self):
        return (
            f"{self.student} paid ₦{self.amount} "
            f"for {self.term}/{self.session} via {self.payment_method}"
        )






class Expense(models.Model):
    title = models.CharField(max_length=255, default='')
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    date = models.DateField()
    session = models.CharField(max_length=150, default='')
    term = models.CharField(max_length=10, default='', choices=Score.TERM_CHOICES)
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name='expenses')
    description = models.TextField(blank=True, null=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        return f"{self.title} - ₦{self.amount}"

    


class Receipt(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    date = models.DateField(auto_now_add=True)
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, default='')
    session = models.CharField(max_length=150, default='')
    term = models.CharField(max_length=10, default='', choices=Score.TERM_CHOICES)
    school = models.ForeignKey(School, on_delete=models.CASCADE)

    def __str__(self):
        return f"Receipt for {self.student} - {self.amount}"


class FeeTemplate(models.Model):
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name="fee_templates")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, default='')
    name = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("school", "school_class", "name")

    def __str__(self):
        return f"{self.name} - {self.school_class}"



class SchoolTermSetting(models.Model):
    TERM_CHOICES = [('1', 'Term 1'), ('2', 'Term 2'), ('3', 'Term 3')]

    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name="term_settings"
    )

    session = models.CharField(
        max_length=30,
        choices=SESSION_CHOICES
    )

    term = models.CharField(
        max_length=1,
        choices=TERM_CHOICES
    )

    next_term_begins = models.DateField(null=True, blank=True)

    is_active = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('school', 'session', 'term')
        ordering = ['-created_at']

    
    def save(self, *args, **kwargs):
        if self.is_active:
            SchoolTermSetting.objects.filter(
                school=self.school,
                is_active=True
            ).exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.school.name} - {self.session} Term {self.term}" 




# ==========================================================
# SMS WALLET
# ==========================================================

class SMSWallet(models.Model):
    school = models.OneToOneField(
        School,
        on_delete=models.CASCADE,
        related_name="sms_wallet"
    )

    balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )
    
    reserved_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )
    updated_at = models.DateTimeField(auto_now=True)

    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def available_balance(self):
        return self.balance - self.reserved_balance

    def __str__(self):
        return f"{self.school.name} SMS Wallet"


# ==========================================================
# SMS WALLET FUNDING
# ==========================================================

class SMSWalletFunding(models.Model):

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("success", "Successful"),
        ("failed", "Failed"),
    ]

    school = models.ForeignKey(
        School,
        on_delete=models.PROTECT,
        related_name="sms_wallet_fundings"
    )

    reference = models.CharField(
        max_length=100,
        unique=True
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    paystack_transaction_id = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    metadata = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    paid_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"{self.school.name} - ₦{self.amount} - {self.status}"


# ==========================================================
# SMS WALLET TRANSACTION LEDGER
# ==========================================================

class SMSWalletTransaction(models.Model):

    TYPE_CHOICES = [
        ("credit", "Wallet Funding"),
        ("debit", "SMS Usage"),
        ("refund", "SMS Refund"),
        ("adjustment", "Balance Adjustment"),
    ]

    wallet = models.ForeignKey(
        SMSWallet,
        on_delete=models.PROTECT,
        related_name="transactions"
    )

    funding = models.OneToOneField(
        SMSWalletFunding,
        on_delete=models.PROTECT,
        related_name="wallet_transaction",
        blank=True,
        null=True
    )

    transaction_type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    balance_before = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    balance_after = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    reference = models.CharField(
        max_length=100,
        unique=True,
        default=uuid.uuid4
    )

    description = models.CharField(
        max_length=255,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return (
            f"{self.wallet.school.name} - "
            f"{self.transaction_type} - ₦{self.amount}"

        )



# ==========================================================
# SMS WALLET RESERVATIONS
# ==========================================================

class SMSWalletReservation(models.Model):

    STATUS_CHOICES = [
        ("reserved", "Reserved"),
        ("charged", "Charged"),
        ("released", "Released"),
    ]

    wallet = models.ForeignKey(
        SMSWallet,
        on_delete=models.PROTECT,
        related_name="reservations"
    )

    reference = models.CharField(
        max_length=100,
        unique=True
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    segments = models.PositiveIntegerField(default=0)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="reserved"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.wallet.school.name} - "
            f"₦{self.amount} - {self.status}"
        )



class RuachSMSProviderWallet(models.Model):
    """
    TECHCENTER's central prepaid SMS provider wallet.
    One record only, managed using pk=1.
    """

    balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    reserved_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    updated_at = models.DateTimeField(auto_now=True)

    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def available_balance(self):
        return self.balance - self.reserved_balance

    def __str__(self):
        return "TECHCENTER Ruach SMS Provider Wallet"


class RuachSMSProviderTransaction(models.Model):

    TYPE_CHOICES = [
        ("funding", "Provider Funding"),
        ("reserve", "SMS Cost Reservation"),
        ("debit", "SMS Provider Charge"),
        ("release", "Reservation Release"),
        ("adjustment", "Balance Adjustment"),
        ("refund", "Provider Refund"),
    ]

    wallet = models.ForeignKey(
        RuachSMSProviderWallet,
        on_delete=models.PROTECT,
        related_name="transactions",
    )

    transaction_type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES,
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    balance_before = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    balance_after = models.DecimalField(
        max_digits=14,
        decimal_places=2,
    )

    reserved_before = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    reserved_after = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    reference = models.CharField(
        max_length=100,
        unique=True,
    )

    school = models.ForeignKey(
        "accounts.School",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="ruach_provider_transactions",
    )

    sms_recipient_log_id = models.PositiveBigIntegerField(
        blank=True,
        null=True,
    )

    description = models.CharField(
        max_length=255,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["transaction_type", "created_at"],
                name="ruach_type_created_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.get_transaction_type_display()} "
            f"₦{self.amount} - {self.reference}"
        )
