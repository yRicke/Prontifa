from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(name="Employee", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name="ID")),
            ("name", models.CharField(max_length=120)),
            ("role", models.CharField(max_length=120, blank=True)),
            ("code", models.CharField(max_length=12, unique=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.CreateModel(name="Knowledge", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name="ID")),
            ("title", models.CharField(max_length=180)),
            ("content", models.TextField()),
        ]),
        migrations.CreateModel(name="Demand", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name="ID")),
            ("title", models.CharField(max_length=180)),
            ("instructions", models.TextField()),
            ("due_date", models.DateField(null=True, blank=True)),
            ("status", models.CharField(max_length=20, choices=[("pending","Pendente"),("doing","Em andamento"),("done","Concluída")], default="pending")),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("employee", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="demands", to="core.employee")),
        ]),
        migrations.CreateModel(name="Training", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name="ID")),
            ("title", models.CharField(max_length=180)),
            ("questions", models.JSONField(default=list)),
            ("answers", models.JSONField(null=True, blank=True)),
            ("score", models.PositiveIntegerField(null=True, blank=True)),
            ("completed_at", models.DateTimeField(null=True, blank=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("employee", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="trainings", to="core.employee")),
        ]),
        migrations.CreateModel(name="Recording", fields=[
            ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name="ID")),
            ("transcript", models.TextField()),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("employee", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="recordings", to="core.employee")),
        ]),
    ]
