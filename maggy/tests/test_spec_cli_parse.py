"""`maggy spec check`: criteria and intent from a markdown spec or an AWG item."""

from __future__ import annotations

from pathlib import Path

from spec_cli_helpers import FakeAwg, Service, check, make_env, personal, spec_file, with_awg

from maggy.speccheck.spec_source import markdown_spec, parse_criteria

ON = {"provider": "ideavalidator"}


def test_parses_dash_and_numbered_criteria_and_skips_other_lines():
    lines = ["- [AC1] First", "  1. [AC2] Second  ", "2) [AC-3] Third", "- plain", "- [ ] box",
             "* [AC4] Star"]
    assert parse_criteria(lines) == [{"id": "AC1", "text": "First"}, {"id": "AC2", "text": "Second"},
                                     {"id": "AC-3", "text": "Third"}, {"id": "AC4", "text": "Star"}]


def test_markdown_intent_is_first_heading_and_paragraph():
    intent, criteria = markdown_spec("# Coupons\n\nOne code per order.\nAt checkout.\n\n"
                                     "- [AC1] Works\n")
    assert intent == "Coupons\n\nOne code per order. At checkout."
    assert criteria == [{"id": "AC1", "text": "Works"}]


def test_file_request_carries_criteria_intent_and_context(tmp_path: Path):
    service = Service("ok")
    env = make_env(tmp_path, service)
    personal(env, {**ON, "audience": "shop owners"})
    result = check(env, tmp_path / "norepo", [str(spec_file(tmp_path)), "--new-product"])
    assert result.exit_code == 0, result.output
    sent = service.sent()
    assert sent["requirements"] == [{"id": "AC1", "text": "A valid code reduces the total"},
                                    {"id": "AC2", "text": "Codes can be stacked"}]
    assert sent["intent"].startswith("Coupon codes\n\nShoppers can apply")
    assert sent["context"]["audience"] == "shop owners"
    assert sent["context"]["existing_app"] is False and sent["depth"] == "quick"
    assert service.requests[0].headers["authorization"] == "Bearer pk-test-SECRET-123"


def test_intent_option_overrides_the_heading(tmp_path: Path):
    service = Service("ok")
    env = make_env(tmp_path, service)
    personal(env, ON)
    result = check(env, tmp_path, [str(spec_file(tmp_path)), "--intent", "Loyalty coupons"])
    assert result.exit_code == 0
    assert service.sent()["intent"] == "Loyalty coupons"


def test_awg_ref_uses_title_and_criteria_via_awg_show(tmp_path: Path):
    service = Service("ok")
    awg = FakeAwg({"work": {"title": "Coupons", "description": "One per order",
                            "acceptance_criteria": ["[AC1] Valid code applies", "No id here"]}})
    env = with_awg(make_env(tmp_path, service), awg)
    personal(env, ON)
    result = check(env, tmp_path, ["AWG-12"])
    assert result.exit_code == 0, result.output
    assert awg.calls == [["/fake/bin/awg", "show", "--json", "--", "AWG-12"]]
    sent = service.sent()
    assert sent["intent"] == "Coupons\n\nOne per order"
    assert sent["requirements"] == [{"id": "AC1", "text": "Valid code applies"},
                                    {"id": "AC2", "text": "No id here"}]


def test_spec_without_criteria_is_a_usage_error(tmp_path: Path):
    service = Service("ok")
    env = make_env(tmp_path, service)
    personal(env, ON)
    result = check(env, tmp_path, [str(spec_file(tmp_path, "# Empty\n\nNothing.\n"))])
    assert result.exit_code == 4
    assert "no acceptance criteria" in result.output and service.requests == []


def test_missing_file_and_failed_awg_lookup_exit_4(tmp_path: Path):
    env = make_env(tmp_path, Service("ok"))
    personal(env, ON)
    assert check(env, tmp_path, [str(tmp_path / "nope.md")]).exit_code == 4
    assert check(env, tmp_path, ["AWG-404"]).exit_code == 4
