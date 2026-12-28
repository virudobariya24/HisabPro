from decimal import Decimal
from io import BytesIO

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _auto_fit_columns(ws):
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val = str(cell.value or '')
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 42)


def _style_excel_header(row, bg_hex='4F46E5'):
    fill = PatternFill(start_color=bg_hex, end_color=bg_hex, fill_type='solid')
    font = Font(bold=True, color='FFFFFF')
    for cell in row:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal='left', vertical='center')


def build_hisab_excel(transactions, filter_label='All Records'):
    """Build an Excel (.xlsx) response for Daily Hisab transactions."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Daily Hisab'

    ws.append(['HisabPro - Daily Hisab Report', f'Filter: {filter_label}'])
    ws['A1'].font = Font(bold=True, size=13, color='1E293B')
    ws.append([])

    cash_in = sum((t.amount for t in transactions if t.payment_mode == 'cash' and t.transaction_type == 'income'), Decimal('0.00'))
    cash_out = sum((t.amount for t in transactions if t.payment_mode == 'cash' and t.transaction_type == 'expense'), Decimal('0.00'))
    online_in = sum((t.amount for t in transactions if t.payment_mode == 'online' and t.transaction_type == 'income'), Decimal('0.00'))
    online_out = sum((t.amount for t in transactions if t.payment_mode == 'online' and t.transaction_type == 'expense'), Decimal('0.00'))

    ws.append(['Cash Net', float(cash_in - cash_out), 'Online Net', float(online_in - online_out), 'Total Net', float((cash_in - cash_out) + (online_in - online_out))])
    for cell in ws[3]:
        cell.font = Font(bold=True)
    ws.append([])

    ws.append(['Date', 'Type', 'Mode', 'Name', 'Note', 'Amount (Rs.)'])
    _style_excel_header(ws[5], '4F46E5')

    for tx in transactions:
        signed = float(tx.amount) if tx.transaction_type == 'income' else -float(tx.amount)
        ws.append([
            tx.date.strftime('%Y-%m-%d'),
            tx.get_transaction_type_display(),
            tx.get_payment_mode_display(),
            tx.category,
            tx.note or '-',
            signed,
        ])

    _auto_fit_columns(ws)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)

    response = HttpResponse(
        buf.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="daily_hisab_report.xlsx"'
    return response


def build_hisab_pdf(transactions, filter_label='All Records'):
    """Build a PDF response for Daily Hisab transactions."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph('<b>HisabPro - Daily Hisab Report</b>', styles['Title']),
        Paragraph(f'Filter: {filter_label}', styles['Normal']),
        Spacer(1, 12),
    ]

    cash_in = sum((t.amount for t in transactions if t.payment_mode == 'cash' and t.transaction_type == 'income'), Decimal('0.00'))
    cash_out = sum((t.amount for t in transactions if t.payment_mode == 'cash' and t.transaction_type == 'expense'), Decimal('0.00'))
    online_in = sum((t.amount for t in transactions if t.payment_mode == 'online' and t.transaction_type == 'income'), Decimal('0.00'))
    online_out = sum((t.amount for t in transactions if t.payment_mode == 'online' and t.transaction_type == 'expense'), Decimal('0.00'))

    summary_data = [
        ['Total Cash', 'Total Online', 'Total Balance'],
        [
            f'Rs. {(cash_in - cash_out):.2f}',
            f'Rs. {(online_in - online_out):.2f}',
            f'Rs. {((cash_in - cash_out) + (online_in - online_out)):.2f}',
        ],
    ]
    summary_table = Table(summary_data, colWidths=[175, 175, 175])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#EEF2FF')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#312E81')),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))
    elements.extend([summary_table, Spacer(1, 14)])

    rows = [['Date', 'Type', 'Mode', 'Name', 'Amount']]
    for tx in transactions:
        prefix = '+' if tx.transaction_type == 'income' else '-'
        rows.append([
            tx.date.strftime('%d-%m-%Y'),
            tx.get_transaction_type_display(),
            tx.get_payment_mode_display(),
            tx.category[:28],
            f'{prefix}Rs. {tx.amount:.2f}',
        ])

    if len(rows) == 1:
        rows.append(['-', '-', '-', 'No transactions found', '-'])

    tx_table = Table(rows, colWidths=[80, 75, 70, 195, 105])
    tx_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4F46E5')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8FAFC')]),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#E2E8F0')),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(tx_table)

    doc.build(elements)
    buf.seek(0)
    response = HttpResponse(buf.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="daily_hisab_report.pdf"'
    return response


def build_investments_excel(sip_list, share_list, other_list):
    """Build an Excel (.xlsx) workbook with separate sheets for SIP, Share, and Other Investments."""
    wb = Workbook()

    # Sheet 1: All SIP
    ws_sip = wb.active
    ws_sip.title = 'All SIP'
    ws_sip.append(['SIP Name', 'Start Date', 'Monthly (Rs.)', 'Months', 'Extra (Rs.)', 'Total Invested (Rs.)', 'Status'])
    _style_excel_header(ws_sip[1], '059669')
    for inv in sip_list:
        ws_sip.append([
            inv.name,
            inv.investment_date.strftime('%Y-%m-%d'),
            float(inv.monthly_amount or inv.invested_amount),
            inv.sip_installments,
            float(inv.extra_amount or Decimal('0.00')),
            float(inv.effective_invested_amount),
            inv.get_status_display(),
        ])
    _auto_fit_columns(ws_sip)

    # Sheet 2: All Share
    ws_share = wb.create_sheet('All Share')
    ws_share.append(['Share Name', 'Purchase Date', 'Price (Rs.)', 'Quantity', 'Total Amount (Rs.)', 'Status'])
    _style_excel_header(ws_share[1], '0284C7')
    for inv in share_list:
        ws_share.append([
            inv.name,
            inv.investment_date.strftime('%Y-%m-%d'),
            float(inv.share_price or Decimal('0.00')),
            float(inv.quantity or Decimal('0.00')),
            float(inv.invested_amount),
            inv.get_status_display(),
        ])
    _auto_fit_columns(ws_share)

    # Sheet 3: Other (only if present)
    if other_list:
        ws_other = wb.create_sheet('Other Investments')
        ws_other.append(['Name', 'Category', 'Date', 'Invested Amount (Rs.)', 'Status'])
        _style_excel_header(ws_other[1], '4F46E5')
        for inv in other_list:
            ws_other.append([
                inv.name,
                inv.get_category_display(),
                inv.investment_date.strftime('%Y-%m-%d'),
                float(inv.invested_amount),
                inv.get_status_display(),
            ])
        _auto_fit_columns(ws_other)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    response = HttpResponse(
        buf.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="my_investments_report.xlsx"'
    return response


def build_investments_pdf(sip_list, share_list, other_list):
    """Build a PDF report with separate sections for All SIP and All Share."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()

    sip_total = sum((inv.effective_invested_amount for inv in sip_list), Decimal('0.00'))
    share_total = sum((inv.effective_invested_amount for inv in share_list), Decimal('0.00'))
    other_total = sum((inv.effective_invested_amount for inv in other_list), Decimal('0.00'))
    grand_total = sip_total + share_total + other_total

    elements = [
        Paragraph('<b>HisabPro - My Investment Report</b>', styles['Title']),
        Spacer(1, 10),
    ]

    summary_table = Table([
        ['Total SIP', 'Total Share', 'Total Invested'],
        [f'Rs. {sip_total:.2f}', f'Rs. {share_total:.2f}', f'Rs. {grand_total:.2f}'],
    ], colWidths=[175, 175, 175])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#EEF2FF')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#312E81')),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
        ('PADDING', (0, 0), (-1, -1), 7),
    ]))
    elements.extend([summary_table, Spacer(1, 14)])

    # Section 1: All SIP
    elements.append(Paragraph('<b>All SIP</b>', styles['Heading3']))
    sip_rows = [['SIP Name', 'Start Date', 'Monthly', 'Months', 'Extra', 'Total Invested', 'Status']]
    for inv in sip_list:
        sip_rows.append([
            inv.name[:24],
            inv.investment_date.strftime('%d-%m-%Y'),
            f'Rs. {(inv.monthly_amount or inv.invested_amount):.2f}',
            f'{inv.sip_installments}',
            f'Rs. {(inv.extra_amount or Decimal("0.00")):.2f}',
            f'Rs. {inv.effective_invested_amount:.2f}',
            inv.get_status_display(),
        ])
    if len(sip_rows) == 1:
        sip_rows.append(['No SIPs', '-', '-', '-', '-', '-', '-'])

    sip_table = Table(sip_rows, colWidths=[120, 70, 70, 45, 65, 95, 60])
    sip_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#059669')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#ECFDF5')]),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#CBD5E1')),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.extend([sip_table, Spacer(1, 14)])

    # Section 2: All Share
    elements.append(Paragraph('<b>All Share</b>', styles['Heading3']))
    share_rows = [['Share Name', 'Date', 'Price', 'Qty', 'Total Amount', 'Status']]
    for inv in share_list:
        share_rows.append([
            inv.name[:26],
            inv.investment_date.strftime('%d-%m-%Y'),
            f'Rs. {(inv.share_price or Decimal("0.00")):.2f}',
            f'{(inv.quantity or Decimal("0.00")):.2f}',
            f'Rs. {inv.invested_amount:.2f}',
            inv.get_status_display(),
        ])
    if len(share_rows) == 1:
        share_rows.append(['No Shares', '-', '-', '-', '-', '-'])

    share_table = Table(share_rows, colWidths=[145, 75, 80, 60, 100, 65])
    share_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0284C7')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F0F9FF')]),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#CBD5E1')),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(share_table)

    if other_list:
        elements.extend([Spacer(1, 14), Paragraph('<b>Other Investments</b>', styles['Heading3'])])
        other_rows = [['Name', 'Category', 'Date', 'Invested Amount', 'Status']]
        for inv in other_list:
            other_rows.append([
                inv.name[:28],
                inv.get_category_display(),
                inv.investment_date.strftime('%d-%m-%Y'),
                f'Rs. {inv.invested_amount:.2f}',
                inv.get_status_display(),
            ])
        other_table = Table(other_rows, colWidths=[150, 110, 80, 115, 70])
        other_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4F46E5')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#CBD5E1')),
            ('PADDING', (0, 0), (-1, -1), 5),
        ]))
        elements.append(other_table)

    doc.build(elements)
    buf.seek(0)
    response = HttpResponse(buf.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="my_investments_report.pdf"'
    return response
