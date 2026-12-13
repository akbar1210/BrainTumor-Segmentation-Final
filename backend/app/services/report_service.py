
import csv
import io
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import (
    getSampleStyleSheet,
    ParagraphStyle,
)
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.evaluation_result import EvaluationResult
from app.models.report_export import ReportExport
from app.models.user import User


CLASS_NAMES = {
    1: "Glioma",
    2: "Meningioma",
    3: "Pituitary",
}

METRIC_NAMES = (
    "dice",
    "iou",
    "precision",
    "recall",
    "specificity",
)


def _load_evaluation(
    db: Session,
    evaluation_id: UUID,
) -> EvaluationResult:
    record = db.scalar(
        select(EvaluationResult).where(
            EvaluationResult.id == evaluation_id
        )
    )

    if record is None:
        raise LookupError(
            "Riwayat evaluasi tidak ditemukan."
        )

    return record


def _get_models(
    evaluation_data: dict[str, Any],
) -> dict[str, Any]:
    """
    Mengambil hasil tiap model dari snapshot evaluasi.
    """

    models = evaluation_data.get("models")

    if not isinstance(models, dict) or not models:
        raise ValueError(
            "Snapshot evaluasi tidak memiliki data model."
        )

    return models


def _format_metric(value: Any) -> str:
    if value is None:
        return "N/A"

    try:
        return f"{float(value) * 100:.2f}%"
    except (TypeError, ValueError):
        return "N/A"


def build_csv_report(
    record: EvaluationResult,
) -> bytes:
    """
    Menghasilkan CSV berisi metrik per model dan kelas.
    Nilai metrik disimpan sebagai rasio 0-1.
    """

    data = record.evaluation_data
    models = _get_models(data)

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)

    writer.writerow([
        "evaluation_id",
        str(record.id),
    ])

    writer.writerow([
        "image_id",
        str(record.image_id),
    ])

    writer.writerow([
        "ground_truth_result_id",
        str(record.ground_truth_result_id or ""),
    ])

    writer.writerow([
        "ground_truth_version",
        record.ground_truth_version,
    ])

    writer.writerow([
        "created_at",
        record.created_at.isoformat()
        if record.created_at
        else "",
    ])

    writer.writerow([])

    writer.writerow([
        "model",
        "class_id",
        "class_name",
        "dice",
        "iou",
        "precision",
        "recall",
        "specificity",
        "true_positive",
        "false_positive",
        "false_negative",
        "true_negative",
    ])

    for model_name, model_data in models.items():
        metrics = model_data.get("metrics", {})
        class_metrics = metrics.get("class_metrics", [])

        for item in class_metrics:
            writer.writerow([
                model_name,
                item.get("class_id"),
                item.get("class_name"),
                item.get("dice"),
                item.get("iou"),
                item.get("precision"),
                item.get("recall"),
                item.get("specificity"),
                item.get("true_positive"),
                item.get("false_positive"),
                item.get("false_negative"),
                item.get("true_negative"),
            ])

        averages = metrics.get("macro_average", {})

        writer.writerow([
            model_name,
            "macro_average",
            "Macro Average",
            averages.get("dice"),
            averages.get("iou"),
            averages.get("precision"),
            averages.get("recall"),
            averages.get("specificity"),
            "",
            "",
            "",
            "",
        ])

    # UTF-8 BOM membantu Excel membaca CSV dengan benar.
    return (
        "\ufeff" + buffer.getvalue()
    ).encode("utf-8")


def build_pdf_report(
    record: EvaluationResult,
) -> bytes:
    """
    Membuat PDF laporan evaluasi dari snapshot tersimpan.
    """

    data = record.evaluation_data
    models = _get_models(data)

    buffer = io.BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="BrainTumor Segmentation Evaluation Report",
        author="BrainTumor-Segmentation",
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        fontSize=18,
        leading=22,
        spaceAfter=8,
    )

    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        alignment=TA_CENTER,
        fontSize=9,
        textColor=colors.grey,
        spaceAfter=18,
    )

    story = []

    story.append(
        Paragraph(
            "BrainTumor-Segmentation",
            title_style,
        )
    )

    story.append(
        Paragraph(
            "Segmentation Evaluation Report",
            subtitle_style,
        )
    )

    story.append(
        Paragraph(
            "<b>Evaluation ID:</b> " + str(record.id),
            styles["Normal"],
        )
    )

    story.append(
        Paragraph(
            "<b>MRI Image ID:</b> " + str(record.image_id),
            styles["Normal"],
        )
    )

    story.append(
        Paragraph(
            "<b>Ground Truth ID:</b> "
            + str(record.ground_truth_result_id or "Unavailable"),
            styles["Normal"],
        )
    )

    story.append(
        Paragraph(
            "<b>Ground Truth Version:</b> "
            + str(record.ground_truth_version),
            styles["Normal"],
        )
    )

    story.append(
        Paragraph(
            "<b>Generated:</b> "
            + datetime.now(timezone.utc).strftime(
                "%Y-%m-%d %H:%M UTC"
            ),
            styles["Normal"],
        )
    )

    story.append(Spacer(1, 8 * mm))

    for model_name, model_data in models.items():
        metrics = model_data.get("metrics", {})
        prediction = model_data.get("prediction", {})
        image_info = metrics.get("image", {})

        story.append(
            Paragraph(
                f"<b>Model: {model_name}</b>",
                styles["Heading2"],
            )
        )

        story.append(
            Paragraph(
                "Prediction version: "
                + str(prediction.get("version", "N/A"))
                + " | Inference time: "
                + str(
                    prediction.get(
                        "inference_time_ms",
                        "N/A",
                    )
                )
                + " ms | Image: "
                + str(image_info.get("width", "N/A"))
                + " x "
                + str(image_info.get("height", "N/A")),
                styles["Normal"],
            )
        )

        story.append(Spacer(1, 3 * mm))

        table_data = [[
            "Class",
            "Dice",
            "IoU",
            "Precision",
            "Recall",
            "Specificity",
        ]]

        for item in metrics.get("class_metrics", []):
            table_data.append([
                str(item.get("class_name", "Unknown")),
                _format_metric(item.get("dice")),
                _format_metric(item.get("iou")),
                _format_metric(item.get("precision")),
                _format_metric(item.get("recall")),
                _format_metric(item.get("specificity")),
            ])

        averages = metrics.get("macro_average", {})

        table_data.append([
            "Macro Average",
            _format_metric(averages.get("dice")),
            _format_metric(averages.get("iou")),
            _format_metric(averages.get("precision")),
            _format_metric(averages.get("recall")),
            _format_metric(averages.get("specificity")),
        ])

        table = Table(
            table_data,
            repeatRows=1,
            colWidths=[
                42 * mm,
                28 * mm,
                28 * mm,
                28 * mm,
                28 * mm,
                32 * mm,
            ],
        )

        table.setStyle(
            TableStyle([
                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, 0),
                    colors.HexColor("#173F35"),
                ),
                (
                    "TEXTCOLOR",
                    (0, 0),
                    (-1, 0),
                    colors.white,
                ),
                (
                    "FONTNAME",
                    (0, 0),
                    (-1, 0),
                    "Helvetica-Bold",
                ),
                (
                    "BACKGROUND",
                    (0, -1),
                    (-1, -1),
                    colors.HexColor("#E8F0EC"),
                ),
                (
                    "FONTNAME",
                    (0, -1),
                    (-1, -1),
                    "Helvetica-Bold",
                ),
                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    0.4,
                    colors.grey,
                ),
                (
                    "FONTSIZE",
                    (0, 0),
                    (-1, -1),
                    8,
                ),
                (
                    "ALIGN",
                    (1, 1),
                    (-1, -1),
                    "CENTER",
                ),
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "MIDDLE",
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    7,
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    7,
                ),
            ])
        )

        story.append(table)
        story.append(Spacer(1, 8 * mm))

    story.append(
        Paragraph(
            "Research note: Metrics are reproduced from the "
            "stored evaluation snapshot. N/A indicates that "
            "a metric could not be calculated from the available "
            "ground-truth and prediction pixels.",
            styles["Italic"],
        )
    )

    document.build(story)

    return buffer.getvalue()


def register_report_export(
    db: Session,
    record: EvaluationResult,
    user: User,
    file_format: str,
) -> ReportExport:
    if file_format not in {"pdf", "csv"}:
        raise ValueError(
            "Format laporan tidak didukung."
        )

    file_name = (
        f"brain-tumor-evaluation-{record.id}.{file_format}"
    )

    export_record = ReportExport(
        evaluation_result_id=record.id,
        created_by_id=user.id,
        file_format=file_format,
        file_name=file_name,
    )

    try:
        db.add(export_record)
        db.commit()
        db.refresh(export_record)

    except Exception:
        db.rollback()
        raise

    return export_record


def get_report_history(
    db: Session,
    user: User,
) -> list[ReportExport]:
    statement = select(ReportExport)

    # Admin dapat melihat semua riwayat ekspor.
    # Pengguna lain hanya melihat ekspor miliknya.
    if user.role != "admin":
        statement = statement.where(
            ReportExport.created_by_id == user.id
        )

    statement = statement.order_by(
        ReportExport.created_at.desc()
    )

    return list(
        db.scalars(statement).all()
    )
