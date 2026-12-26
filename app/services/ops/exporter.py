"""Formula-safe CSV and dependency-free OOXML XLSX MIS report exporters."""

import io
import zipfile
from xml.sax.saxutils import escape as xml_escape


def neutralize_formula(value: object) -> str:
    raw = "" if value is None else str(value)
    if raw and raw[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + raw
    return raw


def _csv_cell(value: object) -> str:
    safe = neutralize_formula(value).replace('"', '""')
    return f'"{safe}"'


def build_mis_csv(kpis: dict, incidents: list, uat_cases: list) -> str:
    lines = [
        ",".join(
            _csv_cell(h) for h in ("Section", "Key", "Status/Severity", "Value/Detail", "Extra", "Note")
        ),
    ]
    for metric in (
        "total_transactions",
        "succeeded",
        "failed",
        "reversed",
        "success_rate_pct",
        "failure_rate_pct",
        "succeeded_amount_cents",
        "reversed_amount_cents",
        "latency_p50_ms",
        "latency_p95_ms",
    ):
        lines.append(
            ",".join(_csv_cell(v) for v in ("KPI", metric, "synthetic", kpis.get(metric, 0), "", ""))
        )
    for inc in incidents:
        lines.append(
            ",".join(
                _csv_cell(v)
                for v in (
                    "INCIDENT",
                    inc.incident_key,
                    f"{inc.status}/{inc.severity}",
                    inc.root_cause_summary,
                    f"affected={inc.affected_count}",
                    inc.resolution_note or "",
                )
            )
        )
    for case in uat_cases:
        lines.append(
            ",".join(
                _csv_cell(v)
                for v in (
                    "UAT",
                    case.case_key,
                    case.status,
                    case.title,
                    case.actual_result or "",
                    "",
                )
            )
        )
    return "\n".join(lines) + "\n"


def _col_name(index: int) -> str:
    name = ""
    n = index + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        name = chr(65 + rem) + name
    return name


def _sheet_xml(rows: list[list[object]]) -> bytes:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>',
    ]
    for r_idx, row in enumerate(rows, start=1):
        parts.append(f'<row r="{r_idx}">')
        for c_idx, val in enumerate(row):
            ref = f"{_col_name(c_idx)}{r_idx}"
            text = xml_escape(neutralize_formula(val))
            # Use inline strings so Excel/LibreOffice never auto-evaluate formulas or strip leading zeros.
            parts.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
        parts.append("</row>")
    parts.append("</sheetData></worksheet>")
    return "".join(parts).encode("utf-8")


def build_mis_xlsx(kpis: dict, incidents: list, uat_cases: list) -> bytes:
    kpi_rows: list[list[object]] = [
        ["Metric", "Value", "Scope"],
        ["total_transactions", kpis.get("total_transactions", 0), "synthetic"],
        ["succeeded", kpis.get("succeeded", 0), "synthetic"],
        ["failed", kpis.get("failed", 0), "synthetic"],
        ["reversed", kpis.get("reversed", 0), "synthetic"],
        ["success_rate_pct", kpis.get("success_rate_pct", 0.0), "synthetic"],
        ["failure_rate_pct", kpis.get("failure_rate_pct", 0.0), "synthetic"],
        ["succeeded_amount_cents", kpis.get("succeeded_amount_cents", 0), "INR minor units"],
        ["reversed_amount_cents", kpis.get("reversed_amount_cents", 0), "INR minor units"],
        ["latency_p50_ms", kpis.get("latency_p50_ms", 0.0), "synthetic"],
        ["latency_p95_ms", kpis.get("latency_p95_ms", 0.0), "synthetic"],
    ]
    inc_rows: list[list[object]] = [
        ["Incident Key", "Status", "Severity", "Error Code", "Upstream", "Affected", "Root Cause", "Note"]
    ]
    for inc in incidents:
        inc_rows.append(
            [
                inc.incident_key,
                inc.status,
                inc.severity,
                inc.error_code,
                inc.upstream_component,
                inc.affected_count,
                inc.root_cause_summary,
                inc.resolution_note or "",
            ]
        )
    uat_rows: list[list[object]] = [["Case Key", "Status", "Title", "Expected", "Actual Result"]]
    for case in uat_cases:
        uat_rows.append(
            [
                case.case_key,
                case.status,
                case.title,
                case.expected_behavior,
                case.actual_result or "",
            ]
        )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet3.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    ).encode("utf-8")
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    ).encode("utf-8")
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        '<sheet name="KPI Summary" sheetId="1" r:id="rId1"/>'
        '<sheet name="Incidents" sheetId="2" r:id="rId2"/>'
        '<sheet name="UAT Cases" sheetId="3" r:id="rId3"/>'
        "</sheets></workbook>"
    ).encode("utf-8")
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet2.xml"/>'
        '<Relationship Id="rId3" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet3.xml"/>'
        '<Relationship Id="rId4" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        "</Relationships>"
    ).encode("utf-8")
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
        '<cellXfs count="1"><xf xfId="0"/></cellXfs>'
        "</styleSheet>"
    ).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles)
        zf.writestr("xl/worksheets/sheet1.xml", _sheet_xml(kpi_rows))
        zf.writestr("xl/worksheets/sheet2.xml", _sheet_xml(inc_rows))
        zf.writestr("xl/worksheets/sheet3.xml", _sheet_xml(uat_rows))
    return buf.getvalue()
