"""Local, temporary edition settings and feature decisions."""

from enum import Enum

from PySide6.QtCore import QSettings

from user_config import get_bridge


LICENSE_TIER_KEY = "license/tier"


class LicenseTier(str, Enum):
    FREE = "free"
    PROFESSIONAL = "professional"


class LicenseFeature(Enum):
    MULTIPLE_SUBMISSIONS = "multiple_submissions"
    NON_ECTD_RECORDS = "non_ectd_records"
    USER_LINKS = "user_links"


class LicenseRequiredError(ValueError):
    def __init__(self, feature: LicenseFeature) -> None:
        self.feature = feature
        messages = {
            LicenseFeature.MULTIPLE_SUBMISSIONS:
                "The free edition allows one eCTD submission per product.\n\n"
                "Professional Edition enables multiple submissions and broader regulatory record review.",
            LicenseFeature.NON_ECTD_RECORDS:
                "This folder does not appear to be an eCTD submission.\n\n"
                "Professional Edition enables review of additional regulatory record collections.",
            LicenseFeature.USER_LINKS: "Professional Edition feature",
        }
        super().__init__(messages[feature])


class LicenseManager:
    def __init__(self, settings: QSettings) -> None:
        self.settings = settings

    def get_license_tier(self) -> LicenseTier:
        bridge = get_bridge(self.settings)
        if bridge is not None:
            value = bridge.value(
                LICENSE_TIER_KEY, LicenseTier.PROFESSIONAL.value,
                validator=lambda stored: LicenseTier(str(stored)),
            )
        else:
            value = self.settings.value(LICENSE_TIER_KEY, LicenseTier.PROFESSIONAL.value)
        try:
            return LicenseTier(str(value))
        except ValueError as error:
            raise ValueError("Invalid license tier: {!r}".format(value)) from error

    def set_license_tier(self, tier: LicenseTier) -> None:
        if not isinstance(tier, LicenseTier):
            raise ValueError("Invalid license tier: {!r}".format(tier))
        bridge = get_bridge(self.settings)
        if bridge is not None:
            try:
                bridge.set_values({LICENSE_TIER_KEY: tier.value})
            except OSError as error:
                raise OSError("Unable to save the license tier.") from error
            return
        existed = self.settings.contains(LICENSE_TIER_KEY)
        previous = self.settings.value(LICENSE_TIER_KEY)
        self.settings.setValue(LICENSE_TIER_KEY, tier.value)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            if existed:
                self.settings.setValue(LICENSE_TIER_KEY, previous)
            else:
                self.settings.remove(LICENSE_TIER_KEY)
            self.settings.sync()
            raise OSError("Unable to save the license tier.")

    def has_feature(self, feature: LicenseFeature) -> bool:
        if not isinstance(feature, LicenseFeature):
            raise ValueError("Unknown license feature: {!r}".format(feature))
        return self.get_license_tier() == LicenseTier.PROFESSIONAL

    def require_feature(self, feature: LicenseFeature) -> None:
        if not self.has_feature(feature):
            raise LicenseRequiredError(feature)

    def require_folder(self, *, is_ectd: bool, existing_submissions: int = 0) -> None:
        if not is_ectd:
            self.require_feature(LicenseFeature.NON_ECTD_RECORDS)
        elif existing_submissions:
            self.require_feature(LicenseFeature.MULTIPLE_SUBMISSIONS)

    def can_create_links(self) -> bool:
        return self.has_feature(LicenseFeature.USER_LINKS)
