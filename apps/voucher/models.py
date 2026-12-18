from django.db import models
from apps.users.models import User
from apps.members.models import Members


# Create your models here.
class Voucher(models. Model):
    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name="voucher",
        null=True,
        blank=True
    )
    expire_date = models.DateField(null=True, blank=True)
    code = models.CharField(max_length=10, null=True, blank=True)
    is_used = models.BooleanField(default=False)
    member = models.ForeignKey(
            Members, 
            on_delete=models.CASCADE, 
            related_name="issued_to",
            null=True,
            blank=True
    )
    discount = models.JSONField(null=True, blank=True)
    used_by_transaction = models.ForeignKey(
        "transactions.Transaction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="used_vouchers"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = "vouchers"
    
    def __str__(self):
        return f"{self.code} - {self.user}"