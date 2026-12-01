from collections import defaultdict
from string import ascii_uppercase, digits

from django.db import migrations, models
from django.utils.crypto import get_random_string


def generate_missing_codes(apps, schema_editor):
    Membership = apps.get_model("core", "Membership")
    employees = Membership.objects.using(schema_editor.connection.alias).filter(role="funcionario")
    missing_code = models.Q(employee_code__isnull=True) | models.Q(employee_code="")
    used_by_company = defaultdict(set)
    for company, code in employees.exclude(missing_code).values_list("tenant_id", "employee_code"):
        used_by_company[company].add(code)

    pending = []
    for employee in employees.filter(missing_code).iterator():
        used = used_by_company[employee.tenant_id]
        while True:
            code = get_random_string(3, ascii_uppercase) + get_random_string(4, digits)
            if code not in used:
                break
        employee.employee_code = code
        used.add(code)
        pending.append(employee)
    employees.bulk_update(pending, ["employee_code"], batch_size=200)


class Migration(migrations.Migration):
    dependencies = [("core", "0003_employee_pairing")]
    operations = [migrations.RunPython(generate_missing_codes, migrations.RunPython.noop)]
