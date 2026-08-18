"""Tests for the Material Design 3 page renderer."""

from homeassistant.util.md3_page import render_md3_page


def test_render_md3_page_escapes_content() -> None:
    """Test title and message are HTML-escaped."""
    page = render_md3_page("<Title>", "A & B")
    assert "&lt;Title&gt;" in page
    assert "A &amp; B" in page
    assert "<script>" not in page


def test_render_md3_page_autoclose() -> None:
    """Test autoclose adds the window.close script."""
    page = render_md3_page("Done", "Close me", autoclose=True)
    assert "<script>window.close()</script>" in page
    assert "prefers-color-scheme: dark" in page
    assert "prefers-reduced-motion" in page
