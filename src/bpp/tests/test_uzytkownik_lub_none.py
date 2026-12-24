"""``bpp.util.orm.uzytkownik_lub_none``."""

from unittest.mock import Mock

import pytest

from bpp.util.orm import uzytkownik_lub_none


@pytest.mark.django_db
def test_uzytkownik_lub_none_istniejacy(admin_user):
    logger = Mock()
    assert uzytkownik_lub_none(admin_user.pk, logger) == admin_user
    logger.warning.assert_not_called()


def test_uzytkownik_lub_none_bez_id():
    logger = Mock()
    assert uzytkownik_lub_none(None, logger) is None
    logger.warning.assert_not_called()


@pytest.mark.django_db
def test_uzytkownik_lub_none_nieistniejacy_ostrzega():
    logger = Mock()
    assert uzytkownik_lub_none(99999, logger) is None
    logger.warning.assert_called_once_with(
        "User with ID 99999 not found, continuing without user"
    )
