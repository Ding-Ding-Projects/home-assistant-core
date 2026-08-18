"""Render minimal browser pages served directly by Home Assistant Core.

Styled with Material Design 3 tokens so core-served pages (OAuth callbacks
and similar) match a Material 3 look without any external assets.
"""

from html import escape

_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{title}</title>
<style>
:root {{
  --md-sys-color-background: #fff8ed;
  --md-sys-color-surface: #fffdf8;
  --md-sys-color-on-surface: #28231f;
  --md-sys-color-on-surface-variant: #655f58;
  --md-sys-color-primary: #c84f3d;
  --md-sys-color-tertiary: #007b78;
  --md-sys-shape-corner-large: 16px;
  --md-sys-shape-corner-medium: 12px;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --md-sys-color-background: #201d1a;
    --md-sys-color-surface: #2c2824;
    --md-sys-color-on-surface: #f4ede4;
    --md-sys-color-on-surface-variant: #cfc5ba;
  }}
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: var(--md-sys-color-background);
  color: var(--md-sys-color-on-surface);
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}}
main {{
  background: var(--md-sys-color-surface);
  border-radius: var(--md-sys-shape-corner-large);
  box-shadow: 0 1px 3px rgb(0 0 0 / 15%);
  padding: 32px;
  max-width: 28rem;
  width: 100%;
  animation: enter 240ms ease-out;
}}
@media (prefers-reduced-motion: reduce) {{
  main {{ animation: none; }}
}}
@keyframes enter {{
  from {{ opacity: 0; transform: translateY(8px); }}
  to {{ opacity: 1; transform: none; }}
}}
h1 {{
  margin: 0 0 8px;
  font-size: 1.375rem;
  font-weight: 600;
  color: var(--md-sys-color-primary);
}}
p {{
  margin: 0;
  line-height: 1.5;
  color: var(--md-sys-color-on-surface-variant);
}}
</style>
{head_extra}
</head>
<body>
<main role="status">
<h1>{title}</h1>
<p>{message}</p>
</main>
</body>
</html>
"""


def render_md3_page(title: str, message: str, *, autoclose: bool = False) -> str:
    """Return a Material Design 3 styled HTML page.

    When autoclose is set the page attempts to close its own window,
    leaving the styled page visible if the browser refuses.
    """
    head_extra = "<script>window.close()</script>" if autoclose else ""
    return _PAGE_TEMPLATE.format(
        title=escape(title), message=escape(message), head_extra=head_extra
    )
