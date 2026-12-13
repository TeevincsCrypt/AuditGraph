"""Investigation report as a PDF (ReportLab). Content comes only from stored graph data and saved answers."""

from __future__ import annotations

import io
import time
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INK = colors.HexColor("#0f172a")
ACCENT = colors.HexColor("#0e7490")


def _p(text, style):
    return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), style)


def build_report(*, title: str, investigation: dict | None, stats: dict, risks: dict, answers: list[dict],
                 entities: list[dict], notes: list[dict], synthetic: bool) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=title, author="AuditGraph")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=INK, fontSize=18, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=ACCENT, fontSize=13, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.2, leading=12.5)
    small = ParagraphStyle("s", parent=body, fontSize=7.8, leading=10, textColor=colors.HexColor("#475569"))
    warn = ParagraphStyle("w", parent=body, textColor=colors.HexColor("#9a3412"))

    story = [_p("AUDITGRAPH — Investigation Report", small), _p(title, h1),
             _p(f"Generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} · graph namespace '{stats.get('namespace')}' "
                f"(HydraDB, built with SelfGraph)", small), Spacer(1, 4)]
    if synthetic:
        story.append(_p("DEMONSTRATION DATA: every company, person and transaction in this report is fictional.", warn))
    story.append(_p(risks.get("disclaimer", ""), small))
    if investigation:
        story += [_p("Investigation", h2), _p(f"{investigation.get('name')} — status: {investigation.get('status')}", body),
                  _p(investigation.get("description") or "", body)]
    story += [_p("Graph coverage", h2)]
    cov = [["Entities", stats.get("entities")], ["Relationships", stats.get("relations")], ["Companies", stats.get("companies")],
           ["People", stats.get("people")], ["Source chunks in HydraDB", (stats.get("hydradb_raw_counts") or {}).get("Chunk")]]
    t = Table(cov, colWidths=[70 * mm, 40 * mm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1"))]))
    story.append(t)

    if entities:
        story.append(_p("Entities in scope", h2))
        for e in entities[:40]:
            story.append(_p(f"• {e.get('name')} ({e.get('type')}) — {e.get('id')}", body))

    story.append(_p("Risk indicators", h2))
    inds = risks.get("indicators", [])
    if not inds:
        story.append(_p("No rule fired on the current graph.", body))
    for ind in inds[:40]:
        story.append(_p(f"[{ind['severity'].upper()}] {ind['title']}", body))
        story.append(_p(f"Rule: {ind['rule']}  Relations: {', '.join(ind['relations'][:8])}", small))

    if answers:
        story += [PageBreak(), _p("Investigator answers (with graph paths and sources)", h2)]
        for a in answers[:12]:
            r = a.get("response", a)
            story.append(_p(f"Q: {r.get('question')}", ParagraphStyle("q", parent=body, textColor=INK, fontName="Helvetica-Bold")))
            story.append(_p(r.get("direct_answer"), body))
            for p in r.get("paths", [])[:4]:
                story.append(_p(f"Path {p['id']}: " + " → ".join(p.get("names", [])), small))
            for s in r.get("sources", [])[:6]:
                story.append(_p(f"{s['sid']} — {s.get('source_id')}: {s['text'][:300]}", small))
            story.append(_p(f"Confidence: {r.get('confidence')} — {r.get('confidence_reason')}", small))
            for lim in r.get("limitations", [])[:4]:
                story.append(_p(f"Limitation: {lim}", small))
            story.append(Spacer(1, 6))
    if notes:
        story.append(_p("Investigator notes", h2))
        for n in notes:
            story.append(_p(f"• {n['body']}", body))
    doc.build(story)
    return buf.getvalue()
