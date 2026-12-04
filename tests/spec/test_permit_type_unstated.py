"""A permit type can say "not stated" for its expiry and online settings, and say "no expiry" outright.

The builder fills what is not stated (Nick, 2026-12-04: 180 days, online 1). That only works if the spec can tell
"not stated" from "stated as unlimited" or "stated as off", so these fields are three-valued.
"""

from __future__ import annotations

import pytest
from epl_delivery.spec.models import PermitTypeAttributes, WorkClassAttributes
from pydantic import ValidationError

PT = {"name": "Fence", "prefix": "FNC"}
WC = {"permit_type": "pt-fence", "name": "New", "workflow": "wf-fence"}


def test_expiry_and_online_settings_are_not_stated_by_default() -> None:
    a = PermitTypeAttributes(**PT)
    assert (a.days_until_expire, a.no_expiry, a.available_online) == (None, False, None)
    assert WorkClassAttributes(**WC).allow_online is None


def test_no_expiry_and_a_number_of_days_cannot_both_be_stated() -> None:
    assert PermitTypeAttributes(**PT, no_expiry=True).days_until_expire is None
    assert PermitTypeAttributes(**PT, days_until_expire=0).days_until_expire == 0
    with pytest.raises(ValidationError, match="no_expiry"):
        PermitTypeAttributes(**PT, no_expiry=True, days_until_expire=90)


def test_a_stated_false_is_kept_as_false() -> None:
    assert PermitTypeAttributes(**PT, available_online=False).available_online is False
    assert WorkClassAttributes(**WC, allow_online=False).allow_online is False


def test_a_work_class_description_is_optional_and_short() -> None:
    assert WorkClassAttributes(**WC).description is None
    assert WorkClassAttributes(**WC, description="Residential fence work.").description == "Residential fence work."
    with pytest.raises(ValidationError):
        WorkClassAttributes(**WC, description="x" * 501)
