from django.db import models


class Exam(models.Model):
    code = models.CharField(max_length=16, unique=True)
    source_path = models.CharField(max_length=500)
    participant_count = models.PositiveIntegerField(default=0)
    rank_denominator = models.PositiveIntegerField(default=0)
    live_class_absent = models.BooleanField(default=False)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.code


class Student(models.Model):
    name = models.CharField(max_length=80)
    class_name = models.CharField(max_length=40)
    exam_no = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["class_name", "name", "exam_no"]
        unique_together = [("name", "class_name", "exam_no")]

    @property
    def display_name(self):
        return f"{self.name}（{self.class_name}）"

    def __str__(self):
        return self.display_name


class ExamRow(models.Model):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="rows")
    name = models.CharField(max_length=80)
    class_name = models.CharField(max_length=40)
    exam_no = models.CharField(max_length=40, blank=True)
    combination = models.CharField(max_length=80, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["exam", "name"]),
            models.Index(fields=["exam", "name", "class_name"]),
        ]


class Score(models.Model):
    exam_row = models.ForeignKey(ExamRow, on_delete=models.CASCADE, related_name="scores")
    subject = models.CharField(max_length=20)
    score_type = models.CharField(max_length=20, default="assigned")
    score = models.FloatField(null=True, blank=True)
    school_rank = models.FloatField(null=True, blank=True)
    rank_percent = models.FloatField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["subject", "score_type"]),
            models.Index(fields=["exam_row", "subject", "score_type"]),
        ]
        unique_together = [("exam_row", "subject", "score_type")]

# Create your models here.
