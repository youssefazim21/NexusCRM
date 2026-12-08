"""HTML rendering for the SaaS CRM.

Small, dependency-free templating helpers. All dynamic values are escaped
to avoid HTML injection.

Design language: a Linear / Vercel / Stripe inspired app shell — a fixed
sidebar, Inter typography, restrained borders, and a single accent color.
"""
from __future__ import annotations

import html
from typing import Any, Iterable

STAGES = ["new", "qualified", "proposal", "negotiation", "won", "lost"]

STAGE_LABELS = {
    "new": "New",
    "qualified": "Qualified",
    "proposal": "Proposal",
    "negotiation": "Negotiation",
    "won": "Won",
    "lost": "Lost",
}

# ---------------------------------------------------------------------------
# Icons — inline, stroke-based SVGs (1.75px) in the Linear/Vercel idiom.
# ---------------------------------------------------------------------------
ICONS: dict[str, str] = {
    "dashboard": (
        '<rect x="3" y="3" width="7" height="9" rx="1.5"/>'
        '<rect x="14" y="3" width="7" height="5" rx="1.5"/>'
        '<rect x="14" y="12" width="7" height="9" rx="1.5"/>'
        '<rect x="3" y="16" width="7" height="5" rx="1.5"/>'
    ),
    "contacts": (
        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/>'
        '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/>'
    ),
    "companies": (
        '<path d="M3 21h18"/>'
        '<path d="M5 21V7l7-4 7 4v14"/>'
        '<path d="M9 9h.01M9 13h.01M9 17h.01M15 9h.01M15 13h.01M15 17h.01"/>'
    ),
    "deals": (
        '<path d="M12 2v20"/>'
        '<path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>'
    ),
    "tasks": (
        '<path d="M9 11l3 3L22 4"/>'
        '<path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>'
    ),
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "logout": (
        '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>'
        '<path d="M16 17l5-5-5-5"/><path d="M21 12H9"/>'
    ),
    "trash": (
        '<path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'
    ),
    "check": '<path d="M20 6L9 17l-5-5"/>',
    "arrow": '<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>',
}


def icon(name: str, cls: str = "icon") -> str:
    """Return an inline SVG for a named icon."""
    path = ICONS.get(name, "")
    return (
        f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{path}</svg>'
    )


def esc(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value))


def money(value: Any) -> str:
    try:
        return f"${float(value):,.0f}"
    except (TypeError, ValueError):
        return "$0"


def _brand_mark() -> str:
    """The NexusCRM logomark — a small gradient glyph."""
    return (
        '<span class="brand-mark" aria-hidden="true">'
        '<svg viewBox="0 0 24 24" fill="none">'
        '<path d="M4 19V5l16 14V5" stroke="currentColor" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg></span>'
    )


def layout(title: str, body: str, *, user: dict | None = None,
           tenant: dict | None = None, active: str = "") -> str:
    nav_items = [
        ("dashboard", "/dashboard", "Dashboard"),
        ("contacts", "/contacts", "Contacts"),
        ("companies", "/companies", "Companies"),
        ("deals", "/deals", "Deals"),
        ("tasks", "/tasks", "Tasks"),
        ("activity", "/activity", "Activity"),
    ]
    nav_html = "".join(
        f'<a class="nav-link{" active" if key == active else ""}" href="{href}">'
        f'{icon(key)}<span>{label}</span></a>'
        for key, href, label in nav_items
    )

    user_block = ""
    if user:
        initials = "".join(
            part[0] for part in str(user.get("full_name") or "?").split()[:2]
        ).upper() or "?"
        tenant_name = esc(tenant.get("name") if tenant else "")
        plan = esc(tenant.get("plan") if tenant else "")
        user_block = (
            '<div class="sidebar-foot">'
            '<div class="user-box">'
            f'<span class="avatar">{esc(initials)}</span>'
            '<span class="user-meta">'
            f'<span class="user-name">{esc(user.get("full_name"))}</span>'
            f'<span class="user-tenant">{tenant_name}'
            f'{f" · {plan}" if plan else ""}</span>'
            '</span>'
            f'<a class="logout" href="/logout" title="Sign out">{icon("logout")}</a>'
            '</div></div>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · NexusCRM</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap">
<link rel="stylesheet" href="/static/style.css">
</head>
<body class="app-body">
<div class="app">
  <aside class="sidebar">
    <a class="brand" href="/dashboard">{_brand_mark()}<span class="brand-text">Nexus<span>CRM</span></span></a>
    <nav class="nav">{nav_html}</nav>
    {user_block}
  </aside>
  <div class="main">
    <main class="container">
{body}
    </main>
    <footer class="footer">NexusCRM — multi-tenant SaaS demo · built with the Python standard library</footer>
  </div>
</div>
</body>
</html>"""


def auth_layout(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · NexusCRM</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap">
<link rel="stylesheet" href="/static/style.css">
</head>
<body class="auth-body">
<div class="auth-shell">
  <div class="auth-aside">
    <a class="brand brand-light" href="/">{_brand_mark()}<span class="brand-text">Nexus<span>CRM</span></span></a>
    <div class="auth-pitch">
      <h2>The CRM your revenue team actually wants to use.</h2>
      <p>Track contacts, companies, and deals in one fast, focused workspace.</p>
      <ul class="auth-points">
        <li>{icon("check")} Multi-tenant workspaces</li>
        <li>{icon("check")} Pipeline &amp; activity tracking</li>
        <li>{icon("check")} Zero-dependency, instant setup</li>
      </ul>
    </div>
    <p class="auth-quote">“We replaced three tools with NexusCRM in a week.”</p>
  </div>
  <div class="auth-card">
    <a class="brand brand-center" href="/">{_brand_mark()}<span class="brand-text">Nexus<span>CRM</span></span></a>
    {body}
  </div>
</div>
</body>
</html>"""


def flash(message: str, kind: str = "info") -> str:
    if not message:
        return ""
    return f'<div class="flash flash-{esc(kind)}">{esc(message)}</div>'


def stat_card(label: str, value: str, hint: str = "") -> str:
    return (
        f'<div class="stat"><div class="stat-label">{esc(label)}</div>'
        f'<div class="stat-value">{esc(value)}</div>'
        f'<div class="stat-hint">{esc(hint)}</div></div>'
    )


def table(headers: Iterable[str], rows: Iterable[Iterable[str]],
          empty: str = "Nothing here yet.") -> str:
    rows = list(rows)
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    if not rows:
        return f'<p class="empty">{esc(empty)}</p>'
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f'<table class="data"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def badge(text: str, kind: str = "") -> str:
    return f'<span class="badge badge-{esc(kind or text.lower())}">{esc(text)}</span>'
