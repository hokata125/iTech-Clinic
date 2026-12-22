from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("itechclinicapp", "0012_prescription_dose_prescription_duration_day_and_more"),
    ]

    operations = [
        migrations.RemoveField(model_name="testresult", name="result_type"),
    ]
