from __future__ import annotations

import json
from typing import Any


def generate_html_report(result: dict[str, Any]) -> str:
    """Generate a sleek, modern dark-mode / cyberpunk interactive HTML report for XRAY results."""
    title = str(result.get("title") or "XRAY Investigation Report")
    module = str(result.get("module") or "xray").upper()
    subcommand = str(result.get("subcommand") or "").lower()
    status = str(result.get("status") or "ok").lower()
    summary = str(result.get("summary") or "")
    generated_at = str(result.get("generated_at") or "")
    target = str(result.get("target") or result.get("findings", {}).get("path") or result.get("findings", {}).get("url") or result.get("findings", {}).get("domain") or result.get("findings", {}).get("address") or "-")

    status_badge_class = "status-ok" if status == "ok" else "status-warn" if status == "warn" else "status-error"

    findings = result.get("findings")
    findings_html = _render_findings(findings) if findings else "<p class='empty-msg'>Tidak ada temuan detail.</p>"

    warnings = result.get("warnings") or []
    errors = result.get("errors") or []
    recommendations = result.get("recommendations") or []

    ai_data = result.get("ai_interpretation")
    ai_html = ""
    if ai_data and isinstance(ai_data, dict):
        ai_status = ai_data.get("status")
        ai_text = ai_data.get("text", "")
        if ai_status == "ok" and ai_text:
            ai_html = f"""
            <section class="card ai-card">
                <div class="card-header">
                    <span class="card-icon">⚡</span>
                    <h2>Rekomendasi & Analysis AI</h2>
                </div>
                <div class="card-body markdown-body">
                    {_escape_html(ai_text).replace(chr(10), '<br>')}
                </div>
            </section>
            """

    warnings_html = ""
    if warnings:
        items = "".join(f"<li>{_escape_html(str(w))}</li>" for w in warnings)
        warnings_html = f"""
        <section class="card warning-card">
            <div class="card-header">
                <span class="card-icon">⚠️</span>
                <h2>Peringatan ({len(warnings)})</h2>
            </div>
            <div class="card-body">
                <ul>{items}</ul>
            </div>
        </section>
        """

    errors_html = ""
    if errors:
        items = "".join(f"<li>{_escape_html(str(e))}</li>" for e in errors)
        errors_html = f"""
        <section class="card error-card">
            <div class="card-header">
                <span class="card-icon">🚨</span>
                <h2>Error ({len(errors)})</h2>
            </div>
            <div class="card-body">
                <ul>{items}</ul>
            </div>
        </section>
        """

    recs_html = ""
    if recommendations:
        items = "".join(f"<li>{_escape_html(str(r))}</li>" for r in recommendations)
        recs_html = f"""
        <section class="card rec-card">
            <div class="card-header">
                <span class="card-icon">💡</span>
                <h2>Catatan & Rekomendasi Modul</h2>
            </div>
            <div class="card-body">
                <ul>{items}</ul>
            </div>
        </section>
        """

    raw_json_str = json.dumps(result, indent=2, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>XRAY Report - {_escape_html(title)}</title>
    <style>
        :root {{
            --bg-color: #0b0f19;
            --card-bg: #111827;
            --card-border: #1f2937;
            --text-main: #e5e7eb;
            --text-muted: #9ca3af;
            --accent-cyan: #06b6d4;
            --accent-green: #10b981;
            --accent-yellow: #f59e0b;
            --accent-red: #ef4444;
            --accent-purple: #8b5cf6;
            --font-mono: 'JetBrains Mono', 'Fira Code', 'Courier New', monospace;
            --font-sans: 'Inter', system-ui, -apple-system, sans-serif;
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            background-color: var(--bg-color);
            color: var(--text-main);
            font-family: var(--font-sans);
            line-height: 1.6;
            padding: 2rem 1rem;
        }}

        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}

        header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding-bottom: 1.5rem;
            border-bottom: 1px solid var(--card-border);
            margin-bottom: 2rem;
            flex-wrap: wrap;
            gap: 1rem;
        }}

        .brand {{
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }}

        .logo {{
            background: linear-gradient(135deg, var(--accent-cyan), var(--accent-purple));
            color: #fff;
            font-weight: 900;
            font-family: var(--font-mono);
            padding: 0.4rem 0.8rem;
            border-radius: 6px;
            font-size: 1.25rem;
            letter-spacing: 1px;
            box-shadow: 0 0 15px rgba(6, 182, 212, 0.4);
        }}

        .title-group h1 {{
            font-size: 1.5rem;
            font-weight: 700;
            color: #fff;
        }}

        .title-group .meta {{
            font-size: 0.875rem;
            color: var(--text-muted);
            font-family: var(--font-mono);
        }}

        .badge {{
            font-family: var(--font-mono);
            font-weight: 700;
            padding: 0.35rem 0.75rem;
            border-radius: 9999px;
            font-size: 0.85rem;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        .status-ok {{
            background-color: rgba(16, 185, 129, 0.15);
            color: var(--accent-green);
            border: 1px solid var(--accent-green);
        }}

        .status-warn {{
            background-color: rgba(245, 158, 11, 0.15);
            color: var(--accent-yellow);
            border: 1px solid var(--accent-yellow);
        }}

        .status-error {{
            background-color: rgba(239, 68, 68, 0.15);
            color: var(--accent-red);
            border: 1px solid var(--accent-red);
        }}

        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2rem;
        }}

        .card {{
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 10px;
            overflow: hidden;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.3);
            margin-bottom: 1.5rem;
        }}

        .card-header {{
            background-color: rgba(255, 255, 255, 0.02);
            padding: 1rem 1.25rem;
            border-bottom: 1px solid var(--card-border);
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }}

        .card-header h2 {{
            font-size: 1.1rem;
            font-weight: 600;
            color: #fff;
        }}

        .card-body {{
            padding: 1.25rem;
        }}

        .summary-box {{
            background: rgba(6, 182, 212, 0.05);
            border-left: 4px solid var(--accent-cyan);
            padding: 1rem;
            border-radius: 4px;
            font-size: 0.95rem;
            color: var(--text-main);
            margin-bottom: 1.5rem;
        }}

        .ai-card {{
            border-color: rgba(139, 92, 246, 0.4);
            background: linear-gradient(180deg, rgba(139, 92, 246, 0.05) 0%, var(--card-bg) 100%);
        }}

        .ai-card .card-header {{
            border-bottom-color: rgba(139, 92, 246, 0.3);
        }}

        .ai-card h2 {{
            color: var(--accent-purple);
        }}

        .warning-card {{
            border-color: rgba(245, 158, 11, 0.4);
        }}

        .error-card {{
            border-color: rgba(239, 68, 68, 0.4);
        }}

        ul {{
            list-style-type: none;
        }}

        li {{
            position: relative;
            padding-left: 1.5rem;
            margin-bottom: 0.5rem;
            font-size: 0.95rem;
        }}

        li::before {{
            content: "•";
            position: absolute;
            left: 0.5rem;
            color: var(--accent-cyan);
        }}

        .warning-card li::before {{ color: var(--accent-yellow); }}
        .error-card li::before {{ color: var(--accent-red); }}

        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.9rem;
            margin-top: 0.5rem;
        }}

        th, td {{
            padding: 0.75rem 1rem;
            text-align: left;
            border-bottom: 1px solid var(--card-border);
        }}

        th {{
            background-color: rgba(255, 255, 255, 0.03);
            color: var(--text-muted);
            font-weight: 600;
            font-family: var(--font-mono);
            text-transform: uppercase;
            font-size: 0.75rem;
            letter-spacing: 0.5px;
        }}

        tr:hover td {{
            background-color: rgba(255, 255, 255, 0.015);
        }}

        .key-col {{
            color: var(--accent-cyan);
            font-family: var(--font-mono);
            width: 30%;
            font-weight: 500;
        }}

        .val-col {{
            word-break: break-all;
        }}

        .val-col pre {{
            font-family: var(--font-mono);
            background: #060911;
            padding: 0.5rem;
            border-radius: 4px;
            overflow-x: auto;
            max-height: 250px;
        }}

        .progress-bar-container {{
            background: #1f2937;
            border-radius: 6px;
            overflow: hidden;
            height: 20px;
            position: relative;
            display: flex;
            align-items: center;
            margin-top: 0.25rem;
        }}

        .progress-bar-fill {{
            height: 100%;
            transition: width 0.3s ease;
        }}

        .progress-text {{
            position: absolute;
            width: 100%;
            text-align: center;
            font-size: 0.75rem;
            font-family: var(--font-mono);
            font-weight: bold;
            color: #fff;
            text-shadow: 0 1px 2px rgba(0,0,0,0.8);
        }}

        .collapsible-btn {{
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--card-border);
            color: var(--text-muted);
            padding: 0.5rem 1rem;
            border-radius: 6px;
            cursor: pointer;
            font-family: var(--font-mono);
            font-size: 0.85rem;
            width: 100%;
            text-align: left;
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-top: 1rem;
        }}

        .collapsible-btn:hover {{
            background: rgba(255, 255, 255, 0.08);
            color: #fff;
        }}

        .collapsible-content {{
            display: none;
            margin-top: 0.5rem;
        }}

        pre.raw-json {{
            background: #060911;
            padding: 1rem;
            border-radius: 6px;
            border: 1px solid var(--card-border);
            font-family: var(--font-mono);
            font-size: 0.8rem;
            color: #a7f3d0;
            max-height: 400px;
            overflow: auto;
        }}

        .search-input {{
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--card-border);
            color: var(--text-main);
            padding: 0.4rem 0.8rem;
            border-radius: 4px;
            font-family: var(--font-sans);
            font-size: 0.85rem;
            outline: none;
            width: 250px;
        }}

        .search-input:focus {{
            border-color: var(--accent-cyan);
            background: rgba(255, 255, 255, 0.1);
        }}

        .inner-btn {{
            margin-top: 0.5rem;
            padding: 0.3rem 0.75rem;
            font-size: 0.8rem;
            background: rgba(6, 182, 212, 0.05);
            border-color: rgba(6, 182, 212, 0.2);
            color: var(--accent-cyan);
        }}

        .inner-btn:hover {{
            background: rgba(6, 182, 212, 0.1);
            color: #fff;
        }}

        footer {{
            text-align: center;
            margin-top: 3rem;
            padding-top: 1.5rem;
            border-top: 1px solid var(--card-border);
            color: var(--text-muted);
            font-size: 0.85rem;
            font-family: var(--font-mono);
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div class="brand">
                <div class="logo">XRAY</div>
                <div class="title-group">
                    <h1>{_escape_html(title)}</h1>
                    <div class="meta">Modul: {module} {subcommand} | Target: {_escape_html(target)}</div>
                </div>
            </div>
            <div>
                <span class="badge {status_badge_class}">Status: {status.upper()}</span>
            </div>
        </header>

        {f'<div class="summary-box">{_escape_html(summary)}</div>' if summary else ''}

        {ai_html}

        <div class="grid">
            <section class="card" style="grid-column: 1 / -1;">
                <div class="card-header" style="justify-content: space-between;">
                    <div style="display: flex; align-items: center; gap: 0.5rem;">
                        <span class="card-icon">🔍</span>
                        <h2>Hasil Analysis & Temuan</h2>
                    </div>
                    <div>
                        <input type="text" id="searchInput" onkeyup="filterFindings()" placeholder="Cari temuan..." class="search-input">
                    </div>
                </div>
                <div class="card-body">
                    {findings_html}
                </div>
            </section>
        </div>

        {warnings_html}
        {errors_html}
        {recs_html}

        <button type="button" class="collapsible-btn" onclick="toggleRawJson()">
            <span>📄 Tampilkan Raw Data (JSON)</span>
            <span id="json-arrow">▼</span>
        </button>
        <div id="raw-json-container" class="collapsible-content">
            <pre class="raw-json">{_escape_html(raw_json_str)}</pre>
        </div>

        <footer>
            AI In Terminal (ai-term) XRAY Visual Report Generator • Generated at {generated_at or 'N/A'}
        </footer>
    </div>

    <script>
        function toggleRawJson() {{
            var content = document.getElementById("raw-json-container");
            var arrow = document.getElementById("json-arrow");
            if (content.style.display === "block") {{
                content.style.display = "none";
                arrow.textContent = "▼";
            }} else {{
                content.style.display = "block";
                arrow.textContent = "▲";
            }}
        }}
        
        function toggleTable(btn) {{
            var content = btn.nextElementSibling;
            if (content.style.display === "block") {{
                content.style.display = "none";
                btn.innerHTML = btn.innerHTML.replace("▲", "▼");
            }} else {{
                content.style.display = "block";
                btn.innerHTML = btn.innerHTML.replace("▼", "▲");
            }}
        }}
        
        function filterFindings() {{
            var input = document.getElementById("searchInput");
            if (!input) return;
            var filter = input.value.toUpperCase();
            var table = document.getElementById("findings-table");
            if (!table) return;
            var trs = table.querySelectorAll(".finding-row");
            for (var i = 0; i < trs.length; i++) {{
                var txtValue = trs[i].textContent || trs[i].innerText;
                if (txtValue.toUpperCase().indexOf(filter) > -1) {{
                    trs[i].style.display = "";
                }} else {{
                    trs[i].style.display = "none";
                }}
            }}
        }}
    </script>
</body>
</html>
"""
    return html


def _render_findings(findings: dict[str, Any]) -> str:
    rows: list[str] = []
    for key, value in findings.items():
        val_html = _render_value(key, value)
        label = key.replace("_", " ").title()
        rows.append(f"<tr class='finding-row'><td class='key-col'>{_escape_html(label)}</td><td class='val-col'>{val_html}</td></tr>")
    return f"<table id='findings-table'><thead><tr><th>Parameter</th><th>Nilai</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"


def _render_value(key: str, value: Any) -> str:
    if key == "entropy" and isinstance(value, dict) and "value" in value:
        val = float(value["value"])
        pct = min(100.0, max(0.0, (val / 8.0) * 100.0))
        color = "var(--accent-green)" if val < 6.5 else "var(--accent-yellow)" if val < 7.5 else "var(--accent-red)"
        assessment = _escape_html(str(value.get("assessment", "")))
        return f"""
        <div>
            <div><strong>{val:.4f} / 8.00</strong> ({assessment})</div>
            <div class="progress-bar-container">
                <div class="progress-bar-fill" style="width: {pct:.1f}%; background-color: {color};"></div>
                <div class="progress-text">{pct:.1f}%</div>
            </div>
        </div>
        """

    if isinstance(value, dict):
        sub_rows = []
        for k, v in value.items():
            sub_rows.append(f"<tr><td class='key-col' style='font-size:0.85rem;'>{_escape_html(str(k))}</td><td class='val-col'>{_render_value(str(k), v)}</td></tr>")
        table_html = f"<table style='margin:0; border: 1px solid var(--card-border); border-radius:4px;'><tbody>{''.join(sub_rows)}</tbody></table>"
        return f"<div><button type='button' class='collapsible-btn inner-btn' onclick='toggleTable(this)'><span>Lihat Detail ({len(value)} items)</span><span>▼</span></button><div class='collapsible-content'>{table_html}</div></div>"

    if isinstance(value, list):
        if not value:
            return "<em>(kosong)</em>"
        if all(isinstance(x, (str, int, float, bool)) for x in value):
            items = "".join(f"<li>{_escape_html(str(x))}</li>" for x in value)
            return f"<ul style='margin:0;'>{items}</ul>"
        if all(isinstance(x, dict) for x in value):
            # Render list of dicts as table
            keys = list(dict.fromkeys(k for d in value for k in d.keys()))
            header = "".join(f"<th>{_escape_html(str(k))}</th>" for k in keys)
            body_rows = []
            for item in value:
                cells = "".join(f"<td>{_escape_html(str(item.get(k, '')))}</td>" for k in keys)
                body_rows.append(f"<tr>{cells}</tr>")
            table_html = f"<table style='margin:0;'><thead><tr>{header}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"
            return f"<div><button type='button' class='collapsible-btn inner-btn' onclick='toggleTable(this)'><span>Lihat Data ({len(value)} baris)</span><span>▼</span></button><div class='collapsible-content'>{table_html}</div></div>"
        return f"<pre>{_escape_html(json.dumps(value, indent=2))}</pre>"

    if isinstance(value, bool):
        badge_color = "var(--accent-green)" if value else "var(--text-muted)"
        return f"<span style='color: {badge_color}; font-weight: bold;'>{'YA' if value else 'TIDAK'}</span>"

    return _escape_html(str(value))


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )

def generate_report(data: dict[str, Any], out_path: str) -> None:
    """Generate and write the HTML report to the specified file path."""
    html_content = generate_html_report(data)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_content)
