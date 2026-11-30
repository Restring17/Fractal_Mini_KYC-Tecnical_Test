import zlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from PIL import Image, ImageFilter

from app.onboarding.adapters.opencv_image import OpenCvImageInspector
from app.onboarding.domain.errors import BlurryImageError, UnsupportedImageError
from app.onboarding.ports import ImageInspector
from tests.onboarding.adapters.images import (
    PNG_SIGNATURE,
    SPECIMEN,
    encode,
    noise,
    plain,
    png_chunk,
    png_header,
    specimen_on_texture,
)


@pytest.fixture(scope="module")
def inspector() -> ImageInspector:
    """Accepts any sharpness, so these tests only depend on the file."""
    return OpenCvImageInspector(min_sharpness=0)


# --- Format: decided by the content. The inspector never receives a name or a Content-Type. ---


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(plain(200, 100, "JPEG"), id="jpeg"),
        pytest.param(plain(200, 100, "PNG"), id="png-even-if-renamed-to-jpg"),
        pytest.param(plain(200, 100, "MPO"), id="mpo-jpeg-from-some-phones"),
    ],
)
def test_accepts_jpeg_and_png_content(inspector: ImageInspector, content: bytes) -> None:
    assert inspector.inspect(content).sharpness == pytest.approx(0, abs=0.01)


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n", id="pdf-renamed-to-png"),
        pytest.param(plain(200, 100, "GIF"), id="gif"),
        pytest.param(plain(200, 100, "BMP"), id="bmp"),
        pytest.param(plain(200, 100, "WEBP"), id="webp"),
        pytest.param(b"\xff\xd8\xff\xe0junk", id="only-the-jpeg-signature"),
    ],
)
def test_rejects_any_other_content(inspector: ImageInspector, content: bytes) -> None:
    with pytest.raises(UnsupportedImageError, match="not a JPEG or PNG"):
        inspector.inspect(content)


def test_rejects_a_bomb_in_the_compressed_metadata(inspector: ImageInspector) -> None:
    """Pillow caps the text it inflates and reports it with a plain ValueError."""
    text = png_chunk(b"zTXt", b"Comment\0\0" + zlib.compress(bytes(2_000_000)))
    content = PNG_SIGNATURE + png_header(200, 100) + text + png_chunk(b"IDAT", b"")

    with pytest.raises(UnsupportedImageError, match="not a JPEG or PNG"):
        inspector.inspect(content)


# --- Limits: read from the header. These files have no pixels, so decoding would fail first. ---


@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
@pytest.mark.parametrize(
    ("width", "height"),
    [
        pytest.param(5001, 5000, id="just-over-25-megapixels"),
        pytest.param(10_000, 10_000, id="pillow-would-only-warn"),
        pytest.param(20_000, 20_000, id="pillow-would-raise-its-own-error"),
    ],
)
def test_rejects_too_many_pixels_before_decoding(
    inspector: ImageInspector, width: int, height: int
) -> None:
    content = PNG_SIGNATURE + png_header(width, height) + png_chunk(b"IDAT", b"")

    with pytest.raises(UnsupportedImageError, match="too many pixels"):
        inspector.inspect(content)


def test_accepts_exactly_25_megapixels(inspector: ImageInspector) -> None:
    assert inspector.inspect(plain(5000, 5000)).sharpness == 0


@pytest.mark.parametrize(("width", "height"), [(1, 1_000_000), (1_000_000, 1), (401, 100)])
def test_rejects_extreme_proportions_that_would_explode_when_resized(
    inspector: ImageInspector, width: int, height: int
) -> None:
    content = PNG_SIGNATURE + png_header(width, height) + png_chunk(b"IDAT", b"")

    with pytest.raises(UnsupportedImageError, match="too elongated"):
        inspector.inspect(content)


@pytest.mark.parametrize(("width", "height"), [(400, 100), (100, 400)])
def test_accepts_proportions_up_to_four_to_one(
    inspector: ImageInspector, width: int, height: int
) -> None:
    assert inspector.inspect(plain(width, height)).sharpness == 0


# --- Real decoding: a valid header is not enough. ---


def test_rejects_a_truncated_jpeg(inspector: ImageInspector) -> None:
    content = SPECIMEN.read_bytes()

    with pytest.raises(UnsupportedImageError, match="could not be decoded"):
        inspector.inspect(content[: len(content) // 2])


def test_rejects_a_png_without_pixels(inspector: ImageInspector) -> None:
    content = PNG_SIGNATURE + png_header(200, 100) + png_chunk(b"IDAT", b"")

    with pytest.raises(UnsupportedImageError, match="could not be decoded"):
        inspector.inspect(content)


def test_rejects_a_bomb_that_hides_its_size_behind_a_second_header(
    inspector: ImageInspector,
) -> None:
    """Pillow keeps the last IHDR (10x10), so the limits pass: the decoder must refuse the file."""
    content = (
        PNG_SIGNATURE
        + png_header(40_000, 40_000)
        + png_header(10, 10)
        + png_chunk(b"IDAT", b"")
        + png_chunk(b"IEND", b"")
    )

    with pytest.raises(UnsupportedImageError, match="could not be decoded"):
        inspector.inspect(content)


def test_accepts_a_png_with_transparency(inspector: ImageInspector) -> None:
    content = encode(Image.new("RGBA", (200, 100), (10, 20, 30, 40)), "PNG")

    assert inspector.inspect(content).sharpness == 0


# --- Sharpness: variance of the Laplacian at 1000 px wide, on the central 70 %. ---


def test_sharpness_is_the_laplacian_variance_of_the_central_region(
    inspector: ImageInspector,
) -> None:
    """One white pixel gives -4, 1, 1, 1 and 1 times 255, with mean 0, over 700 x 350 pixels."""
    image = Image.new("L", (1000, 500), 0)
    image.putpixel((500, 250), 255)

    analysis = inspector.inspect(encode(image, "PNG"))

    assert analysis.sharpness == pytest.approx(255**2 * 20 / (700 * 350))


@pytest.mark.parametrize(
    "position",
    [
        pytest.param((140, 250), id="left"),
        pytest.param((860, 250), id="right"),
        pytest.param((500, 65), id="top"),
        pytest.param((500, 435), id="bottom"),
    ],
)
def test_sharpness_ignores_what_is_outside_the_central_region(
    inspector: ImageInspector, position: tuple[int, int]
) -> None:
    image = Image.new("L", (1000, 500), 0)
    image.putpixel(position, 255)

    assert inspector.inspect(encode(image, "PNG")).sharpness == 0


def test_sharpness_of_a_large_image_is_measured_at_1000_px(
    inspector: ImageInspector,
) -> None:
    image = noise(1000, 500)
    doubled = image.resize((2000, 1000), Image.Resampling.NEAREST)

    expected = inspector.inspect(encode(image, "PNG")).sharpness

    assert expected > 1000
    assert inspector.inspect(encode(doubled, "PNG")).sharpness == pytest.approx(expected)


def test_shrinking_averages_the_pixels_instead_of_skipping_them(
    inspector: ImageInspector,
) -> None:
    """Each pixel averages 4 x 4 independent ones, so the variance drops to 1/16.

    Skipping pixels would keep fine noise and make a poor photo look sharp.
    """
    full_size = inspector.inspect(encode(noise(1000, 500), "PNG")).sharpness

    reduced = inspector.inspect(encode(noise(4000, 2000), "PNG")).sharpness

    assert reduced == pytest.approx(full_size / 16, rel=0.15)


def test_sharpness_of_a_small_image_is_measured_at_1000_px(
    inspector: ImageInspector,
) -> None:
    image = noise(500, 250)
    enlarged = image.resize((1000, 500), Image.Resampling.BILINEAR)

    expected = inspector.inspect(encode(enlarged, "PNG")).sharpness

    assert expected > 1000
    assert inspector.inspect(encode(image, "PNG")).sharpness == pytest.approx(expected, rel=0.05)


def test_rejects_a_blurry_image() -> None:
    with Image.open(SPECIMEN) as image:
        blurred = image.convert("RGB").filter(ImageFilter.GaussianBlur(6))

    with pytest.raises(BlurryImageError):
        OpenCvImageInspector(min_sharpness=60).inspect(encode(blurred, "JPEG"))


def test_rejects_a_blurry_document_on_a_sharp_textured_background() -> None:
    with pytest.raises(BlurryImageError):
        OpenCvImageInspector(min_sharpness=60).inspect(specimen_on_texture(blurred=True))


def test_accepts_a_sharp_document_on_the_same_background() -> None:
    analysis = OpenCvImageInspector(min_sharpness=60).inspect(specimen_on_texture(blurred=False))

    assert analysis.sharpness > 60


# --- Face: YuNet on the real model shipped with the API. ---


def test_detects_the_face_of_a_dni(inspector: ImageInspector) -> None:
    assert inspector.inspect(SPECIMEN.read_bytes()).face_detected is True


def test_detects_the_face_in_a_high_resolution_photo(inspector: ImageInspector) -> None:
    """At full size the face is about 1000 px, beyond the 300 px that YuNet was trained for."""
    with Image.open(SPECIMEN) as image:
        photo = image.convert("RGB").resize((4184, 2000), Image.Resampling.BICUBIC)

    assert inspector.inspect(encode(photo, "JPEG")).face_detected is True


def test_detects_the_face_in_a_photo_rotated_by_its_exif_orientation(
    inspector: ImageInspector,
) -> None:
    """Phones often store the pixels sideways and the rotation as metadata."""
    with Image.open(SPECIMEN) as image:
        sideways = image.convert("RGB").transpose(Image.Transpose.ROTATE_90)
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90 degrees clockwise to display.
    buffer = BytesIO()
    sideways.save(buffer, format="JPEG", exif=exif)

    assert inspector.inspect(buffer.getvalue()).face_detected is True


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(plain(1000, 600), id="plain"),
        pytest.param(encode(noise(1000, 600), "PNG"), id="texture"),
    ],
)
def test_reports_no_face_when_there_is_none(inspector: ImageInspector, content: bytes) -> None:
    assert inspector.inspect(content).face_detected is False


def test_reports_no_face_when_the_photo_of_the_document_is_covered(
    inspector: ImageInspector,
) -> None:
    """The rest of the card (text, crest, hologram) must not count as a face."""
    with Image.open(SPECIMEN) as image:
        covered = image.convert("RGB")
    covered.paste((128, 128, 128), (80, 45, 200, 240))
    covered.paste((128, 128, 128), (350, 45, 415, 100))

    assert inspector.inspect(encode(covered, "PNG")).face_detected is False


def test_one_inspector_can_be_shared_between_threads(inspector: ImageInspector) -> None:
    """The detector keeps the input size as state, so concurrent calls could mix their images."""
    contents = [SPECIMEN.read_bytes(), plain(300, 300), plain(300, 900)] * 10

    with ThreadPoolExecutor(max_workers=8) as pool:
        faces = [analysis.face_detected for analysis in pool.map(inspector.inspect, contents)]

    assert faces == [True, False, False] * 10
