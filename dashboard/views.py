import re
from collections import defaultdict

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render

from .models import Exam, ExamRow, Score, Student


SCORE_TYPES = {"assigned", "raw"}
METRICS = {"score", "rank"}
SUBJECTS = ["总分", "语文", "数学", "英语", "物理", "化学", "生物", "政治", "历史", "地理"]
LIVE_CLASSES = {"A1", "甲1"}
CLASS_SUBJECTS = {
    "A3": ["物理", "化学", "地理"],
    "A6": ["物理", "化学", "地理"],
    "甲7": ["物理", "化学", "地理"],
    "甲10": ["物理", "化学", "政治"],
    "A9": ["物理", "化学", "政治"],
    "A10": ["政治", "历史", "地理"],
}
DEFAULT_ELECTIVES = ["物理", "化学", "生物"]


def index(request):
    return render(request, "dashboard/index.html")


def meta(request):
    classes = list(set(Student.objects.values_list("class_name", flat=True)))
    classes.sort(key=class_sort_key)
    subjects = list(Score.objects.values_list("subject", flat=True).distinct().order_by("subject"))
    subjects = [s for s in SUBJECTS if s in subjects] + [s for s in subjects if s not in SUBJECTS]
    latest_exam = Exam.objects.order_by("-code").first()
    class_subjects = {class_name: subjects_for_class(class_name) for class_name in classes}
    return JsonResponse(
        {
            "classes": classes,
            "subjects": subjects,
            "latestExam": latest_exam.code if latest_exam else "",
            "rawAssignedSubjects": ["总分", "化学", "生物", "政治", "地理"],
            "classSubjects": class_subjects,
        }
    )


def students(request):
    class_name = request.GET.get("class_name", "")
    qs = Student.objects.filter(class_name=class_name).order_by("exam_no", "name")
    return JsonResponse(
        {
            "students": [
                {"id": student.id, "name": student.name, "className": student.class_name, "examNo": student.exam_no}
                for student in qs
            ]
        }
    )


def series(request):
    subject = request.GET.get("subject", "总分")
    score_type = request.GET.get("score_type", "assigned")
    metric = request.GET.get("metric", "score")
    class_name = request.GET.get("class_name", "")
    student_id = request.GET.get("student_id")

    if score_type not in SCORE_TYPES:
        score_type = "assigned"
    if metric not in METRICS:
        metric = "score"

    exams = list(Exam.objects.order_by("code"))
    if student_id:
        student = get_object_or_404(Student, id=student_id)
    else:
        student = Student.objects.filter(class_name=class_name).order_by("name").first()

    allowed_subjects = subjects_for_class(student.class_name if student else class_name)
    student_points = build_student_points(student, exams, subject, score_type, metric) if student else []
    class_points = build_class_points(class_name or (student.class_name if student else ""), exams, subject, score_type, metric)

    return JsonResponse(
        {
            "exams": [exam.code for exam in exams],
            "student": {"id": student.id, "name": student.name, "className": student.class_name} if student else None,
            "studentPoints": student_points,
            "classPoints": class_points,
            "subjectTable": build_subject_table(student, exams, score_type, allowed_subjects) if student else {"subjects": allowed_subjects, "rows": []},
            "allowedSubjects": allowed_subjects,
            "metric": metric,
            "scoreType": score_type,
            "subject": subject,
        }
    )


def build_subject_table(student, exams, score_type, subjects):
    rows_by_exam = rows_for_names([student.name], exams)
    rows = []
    for exam in exams:
        exam_row = pick_row(rows_by_exam.get((exam.id, student.name), []), student)
        cells = []
        for subject in subjects:
            point = point_from_row(exam, exam_row, subject, score_type, "score")
            cells.append(
                {
                    "subject": subject,
                    "value": point["value"],
                    "absent": point["absent"],
                    "rankPercent": point["rankPercent"],
                }
            )
        rows.append({"exam": exam.code, "cells": cells, "liveClassAbsent": exam.live_class_absent})
    return {"subjects": subjects, "rows": rows}


def build_student_points(student, exams, subject, score_type, metric):
    rows_by_exam = rows_for_names([student.name], exams)
    points = []
    for exam in exams:
        row = pick_row(rows_by_exam.get((exam.id, student.name), []), student)
        point = point_from_row(exam, row, subject, score_type, metric)
        point["exam"] = exam.code
        points.append(point)
    return points


def build_class_points(class_name, exams, subject, score_type, metric):
    roster = list(Student.objects.filter(class_name=class_name).order_by("exam_no", "name"))
    rows_by_exam = rows_for_names([student.name for student in roster], exams)
    points = []
    for exam in exams:
        values = []
        missing = 0
        for student in roster:
            row = pick_row(rows_by_exam.get((exam.id, student.name), []), student)
            point = point_from_row(exam, row, subject, score_type, metric)
            if point["absent"]:
                missing += 1
            values.append(point["value"] if point["value"] is not None else (100 if metric == "rank" else 0))
        avg = round(sum(values) / len(values), 2) if values else None
        points.append(
            {
                "exam": exam.code,
                "value": avg,
                "missing": missing,
                "liveClassAbsent": exam.live_class_absent,
                "participantCount": exam.participant_count,
                "rankDenominator": exam.rank_denominator,
            }
        )
    return points


def rows_for_names(names, exams):
    names = [name for name in set(names) if name]
    if not names:
        return {}
    exam_ids = [exam.id for exam in exams]
    rows = (
        ExamRow.objects.filter(exam_id__in=exam_ids, name__in=names)
        .prefetch_related("scores")
        .order_by("exam_id", "name", "class_name", "exam_no")
    )
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row.exam_id, row.name)].append(row)
    return grouped


def pick_row(rows, student):
    if not rows:
        return None
    exact = [row for row in rows if row.class_name == student.class_name]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        by_exam_no = [row for row in exact if row.exam_no and row.exam_no == student.exam_no]
        return by_exam_no[0] if by_exam_no else exact[0]
    if student.class_name in LIVE_CLASSES:
        return None
    return rows[0] if len(rows) == 1 else None


def point_from_row(exam, row, subject, score_type, metric):
    if row is None:
        return absent_point(exam, metric)
    score = next(
        (
            item
            for item in row.scores.all()
            if item.subject == subject and item.score_type == score_type
        ),
        None,
    )
    if score is None and score_type == "raw":
        score = next(
            (
                item
                for item in row.scores.all()
                if item.subject == subject and item.score_type == "assigned"
            ),
            None,
        )
    if score is None or score.score is None:
        return absent_point(exam, metric)
    value = score.rank_percent if metric == "rank" else score.score
    if metric == "rank" and value is None:
        return absent_point(exam, metric)
    return {
        "value": round(value, 2),
        "score": score.score,
        "schoolRank": score.school_rank,
        "rankPercent": round(score.rank_percent, 2) if score.rank_percent is not None else None,
        "absent": False,
        "ambiguous": False,
        "className": row.class_name,
        "examNo": row.exam_no,
        "liveClassAbsent": exam.live_class_absent,
        "participantCount": exam.participant_count,
        "rankDenominator": exam.rank_denominator,
    }


def absent_point(exam, metric="score"):
    return {
        "value": 100 if metric == "rank" else 0,
        "score": None,
        "schoolRank": None,
        "rankPercent": None,
        "absent": True,
        "ambiguous": False,
        "className": "",
        "examNo": "",
        "liveClassAbsent": exam.live_class_absent,
        "participantCount": exam.participant_count,
        "rankDenominator": exam.rank_denominator,
    }


def class_sort_key(class_name):
    match = re.fullmatch(r"(A|甲)(\d+)", class_name or "")
    if not match:
        return (9, class_name or "")
    prefix, number = match.groups()
    return (0 if prefix == "A" else 1, int(number))


def subjects_for_class(class_name):
    if not class_name:
        return DEFAULT_ELECTIVES
    electives = CLASS_SUBJECTS.get(class_name, DEFAULT_ELECTIVES)
    if len(electives) >= 6:
        return electives[:6]
    # 组合信息里只给到了首要选科方向时，补上其余必显示科目。
    if electives == ["物理", "化学", "地理"]:
        return ["物理", "化学", "地理", "语文", "数学", "英语"]
    if electives == ["物理", "化学", "政治"]:
        return ["物理", "化学", "政治", "语文", "数学", "英语"]
    if electives == ["政治", "历史", "地理"]:
        return ["政治", "历史", "地理", "语文", "数学", "英语"]
    return ["物理", "化学", "生物", "语文", "数学", "英语"]
