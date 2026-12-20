from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from .managers import UserManager

# Create your models here.
class User(AbstractBaseUser, PermissionsMixin):
    id          =   models.AutoField(primary_key=True)
    email       =   models.EmailField(max_length=100, unique=True)
    is_admin    =   models.BooleanField(default=False)
    first_name  =   models.CharField(max_length=100)
    last_name   =   models.CharField(max_length=100)
    gender      =   models.CharField(max_length=10, null=True, blank=True)
    # date_of_birth = models.DateField(null=True,blank=True)
    is_active   =   models.BooleanField(default=True)
    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    
    def __str__(self):
        return f"{self.first_name} {self.last_name}"
    
    
class FaceEvent(models.Model):
    """Isang image na ina-upload ng TVT device via FTP."""
    STATUS = [
        ("pending", "Pending"),
        ("matched", "Matched"),
        ("rejected", "Rejected"),
        ("error", "Error"),
    ]
 
    device_ip = models.GenericIPAddressField(null=True, blank=True)
    filename = models.CharField(max_length=255)
    image = models.CharField(max_length=500)  # path sa disk
    received_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=STATUS, default="pending")
    matched_user_id = models.CharField(max_length=64, blank=True)
    similarity = models.FloatField(null=True, blank=True)
    note = models.TextField(blank=True)
 
    class Meta:
        ordering = ["-received_at"]
 
    def __str__(self):
        return f"{self.filename} [{self.status}]"
    

# apps/users/models.py

class StaffAttendance(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="staff_attendance"
    )
    date = models.DateField()
    time_in = models.DateTimeField(null=True, blank=True)
    time_out = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-time_in"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "date"],
                name="unique_staff_attendance_per_day"
            )
        ]

    def __str__(self):
        return f"{self.user} - {self.date}"