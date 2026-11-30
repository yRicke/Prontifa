from django.db import models

class Employee(models.Model):
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=120, blank=True)
    code = models.CharField(max_length=12, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Demand(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="demands")
    title = models.CharField(max_length=180)
    instructions = models.TextField()
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=[("pending","Pendente"),("doing","Em andamento"),("done","Concluída")], default="pending")
    created_at = models.DateTimeField(auto_now_add=True)

class Knowledge(models.Model):
    title = models.CharField(max_length=180)
    content = models.TextField()

class Training(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="trainings")
    title = models.CharField(max_length=180)
    questions = models.JSONField(default=list)
    answers = models.JSONField(null=True, blank=True)
    score = models.PositiveIntegerField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Recording(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="recordings")
    transcript = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
