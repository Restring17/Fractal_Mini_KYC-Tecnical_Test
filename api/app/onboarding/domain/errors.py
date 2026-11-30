"""Reasons why a submission cannot be evaluated. Nothing is recorded when one is raised."""


class UnsupportedImageError(Exception):
    """The file is not a JPEG or PNG that can be processed safely (RF-ONB-08)."""


class BlurryImageError(Exception):
    """The image sharpness is below the configured minimum (RF-ONB-10)."""
