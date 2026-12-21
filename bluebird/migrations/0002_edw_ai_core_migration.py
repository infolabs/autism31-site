# Non-destructive migration aligning `AIDecisionTrace` with core `edw.ai.models.BaseAIDecisionTrace`.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bluebird", "0001_initial"),
    ]

    operations = [
        migrations.RenameField(
            model_name="aidecisiontrace",
            old_name="gold_layout",
            new_name="gold_routing_target",
        ),
        migrations.AlterField(
            model_name="aidecisiontrace",
            name="gold_routing_target",
            field=models.CharField(
                blank=True,
                max_length=64,
                verbose_name="Целевой маршрут / профиль (Gold)",
            ),
        ),
        migrations.AddField(
            model_name="aidecisiontrace",
            name="gold_meta",
            field=models.JSONField(
                blank=True,
                default=dict,
                verbose_name="Доменная метаинформация эталона",
            ),
        ),
        migrations.AlterField(
            model_name="aidecisiontrace",
            name="trace_kind",
            field=models.CharField(
                db_index=True,
                default="entity",
                max_length=32,
                verbose_name="Тип трассы",
            ),
        ),
        migrations.AlterField(
            model_name="aidecisiontrace",
            name="gold_answers",
            field=models.JSONField(
                blank=True,
                default=dict,
                verbose_name="Эталонные ответы эксперта (Gold)",
            ),
        ),
        migrations.AlterModelOptions(
            name="person",
            options={
                "verbose_name": "Персона",
                "verbose_name_plural": "Персоналии и специалисты",
            },
        ),
    ]
