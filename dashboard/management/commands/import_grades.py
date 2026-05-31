from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction
from openpyxl import load_workbook

from dashboard.models import Exam, ExamRow, Score, Student


SUBJECTS = ["总分", "语文", "数学", "英语", "物理", "化学", "生物", "政治", "历史", "地理"]
RAW_ASSIGNED_SUBJECTS = {"总分", "化学", "生物", "政治", "地理"}
LIVE_CLASSES = {"A1", "甲1"}


class Command(BaseCommand):
    help = "Import Qin'an No.1 High School grade summary workbooks."

    def add_arguments(self, parser):
        parser.add_argument(
            "--data-dir",
            default="历次考试数据",
            help="Directory containing exam folders named by date.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        data_dir = Path(options["data_dir"])
        if not data_dir.exists():
            raise SystemExit(f"Data directory not found: {data_dir}")

        Exam.objects.all().delete()
        Student.objects.all().delete()

        imported = []
        for exam_dir in sorted(p for p in data_dir.iterdir() if p.is_dir()):
            source = self.pick_school_summary(exam_dir)
            if not source:
                self.stdout.write(self.style.WARNING(f"{exam_dir.name}: no school summary found"))
                continue

            exam = self.import_workbook(exam_dir.name, source)
            imported.append(exam)
            live_note = "直播班缺考" if exam.live_class_absent else "直播班参加"
            self.stdout.write(
                f"{exam.code}: {exam.participant_count} rows, denominator {exam.rank_denominator}, {live_note}"
            )

        if imported:
            latest = imported[-1]
            self.rebuild_latest_students(latest, imported)
            self.stdout.write(self.style.SUCCESS(f"Imported {len(imported)} exams; latest roster: {latest.code}"))

    def pick_school_summary(self, exam_dir):
        qinan_root = exam_dir / "各校分析" / "秦安一中"
        preferred = [
            qinan_root / "校整体分析" / "总分汇总表" / "总分汇总表.xlsx",
            qinan_root / "总分汇总表" / "本校总分汇总表.xlsx",
            qinan_root / "总分汇总表" / "总分汇总表.xlsx",
        ]
        for path in preferred:
            if path.exists():
                return path

        candidates = []
        if qinan_root.exists():
            for path in qinan_root.rglob("*.xlsx"):
                if path.name in {"总分汇总表.xlsx", "本校总分汇总表.xlsx"} and "班总分汇总表" not in path.name:
                    candidates.append(path)
        if not candidates:
            return None
        candidates.sort(key=lambda p: (0 if "校整体分析" in str(p) else 1, len(p.parts), str(p)))
        return candidates[0]

    def import_workbook(self, code, source):
        workbook = load_workbook(source, read_only=False, data_only=True)
        sheet = workbook.active
        headers = self.read_headers(sheet)
        rows = list(self.iter_data_rows(sheet, headers))
        classes = {row["班级"] for row in rows if row.get("班级")}
        live_class_absent = not bool(classes & LIVE_CLASSES)
        denominator = len(rows) + (80 if live_class_absent else 0)

        exam = Exam.objects.create(
            code=code,
            source_path=str(source),
            participant_count=len(rows),
            rank_denominator=denominator,
            live_class_absent=live_class_absent,
        )

        exam_rows = []
        row_payloads = []
        for row in rows:
            exam_rows.append(
                ExamRow(
                    exam=exam,
                    name=str(row.get("姓名", "")).strip(),
                    class_name=str(row.get("班级", "")).strip(),
                    exam_no=str(row.get("考号", "") or "").strip(),
                    combination=str(row.get("组合系列", "") or "").strip(),
                )
            )
            row_payloads.append(row)
        created_rows = ExamRow.objects.bulk_create(exam_rows, batch_size=1000)

        scores = []
        for exam_row, row in zip(created_rows, row_payloads):
            for subject in SUBJECTS:
                seen_score_types = set()
                for score_type, score_col in self.score_columns(row, subject):
                    if score_type in seen_score_types:
                        continue
                    seen_score_types.add(score_type)
                    rank = self.to_float(row.get(f"{subject}校名"))
                    rank_percent = rank / denominator * 100 if rank and denominator else None
                    scores.append(
                        Score(
                            exam_row=exam_row,
                            subject=subject,
                            score_type=score_type,
                            score=self.to_float(row.get(score_col)),
                            school_rank=rank,
                            rank_percent=rank_percent,
                        )
                    )
        Score.objects.bulk_create(scores, batch_size=3000)
        return exam

    def read_headers(self, sheet):
        headers = {}
        current_top = ""
        for col in range(1, sheet.max_column + 1):
            top = sheet.cell(2, col).value
            sub = sheet.cell(3, col).value
            if top not in (None, ""):
                current_top = str(top).strip()
            if sub not in (None, ""):
                header = f"{current_top}{str(sub).strip()}"
            elif top not in (None, ""):
                header = str(top).strip()
            else:
                continue
            headers[header] = col
        return headers

    def iter_data_rows(self, sheet, headers):
        name_col = headers.get("姓名")
        class_col = headers.get("班级")
        if not name_col or not class_col:
            return
        for row_index in range(4, sheet.max_row + 1):
            name = sheet.cell(row_index, name_col).value
            class_name = sheet.cell(row_index, class_col).value
            if not name or not class_name:
                continue
            row = {}
            for header, col in headers.items():
                row[header] = sheet.cell(row_index, col).value
            yield row

    def score_columns(self, row, subject):
        if subject in RAW_ASSIGNED_SUBJECTS:
            assigned = f"{subject}赋分分数"
            raw = f"{subject}原始分分数"
            if assigned in row or raw in row:
                if assigned in row:
                    yield "assigned", assigned
                if raw in row:
                    yield "raw", raw
                return
        fallback = f"{subject}分数"
        assigned = f"{subject}赋分分数"
        raw = f"{subject}原始分分数"
        if fallback in row:
            yield "assigned", fallback
        elif raw in row:
            yield "assigned", raw
        elif assigned in row:
            yield "assigned", assigned

        if subject in RAW_ASSIGNED_SUBJECTS:
            if fallback in row:
                yield "raw", fallback
            elif raw in row:
                yield "raw", raw

    def rebuild_latest_students(self, latest_exam, imported_exams):
        roster_rows = list(latest_exam.rows.exclude(class_name__in=LIVE_CLASSES))
        for class_name in sorted(LIVE_CLASSES):
            live_exam = next(
                (
                    exam
                    for exam in reversed(imported_exams)
                    if exam.rows.filter(class_name=class_name).exists()
                ),
                None,
            )
            if live_exam:
                roster_rows.extend(live_exam.rows.filter(class_name=class_name))

        seen = Counter((row.name, row.class_name, row.exam_no) for row in roster_rows)
        students = [
            Student(name=name, class_name=class_name, exam_no=exam_no)
            for name, class_name, exam_no in seen
            if name and class_name
        ]
        Student.objects.bulk_create(students, batch_size=1000)

    def to_float(self, value):
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
