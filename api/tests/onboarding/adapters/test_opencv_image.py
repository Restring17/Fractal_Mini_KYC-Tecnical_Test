import zlib
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from cv2.typing import MatLike, Size
from PIL import Image, ImageFilter

from app.onboarding.adapters.opencv_image import OpenCvImageInspector
from app.onboarding.domain.errors import BlurryImageError, UnsupportedImageError
from app.onboarding.domain.models import ImageAnalysis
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


@pytest.mark.parametrize("angle", [90, 180, 270])
def test_detects_the_face_of_a_dni_rotated_without_exif(
    inspector: ImageInspector, angle: int
) -> None:
    """A phone held flat over the document may not record its orientation."""
    assert inspector.inspect(_rotated_specimen(angle)).face_detected is True


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(plain(1000, 600), id="plain"),
        pytest.param(encode(noise(1000, 600), "PNG"), id="texture"),
    ],
)
def test_reports_no_face_when_there_is_none(inspector: ImageInspector, content: bytes) -> None:
    assert inspector.inspect(content).face_detected is False


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_reports_no_face_when_the_photo_of_the_document_is_covered(
    inspector: ImageInspector, angle: int
) -> None:
    """The rest of the card (text, crest, hologram) must not count as a face, however it lies."""
    with Image.open(SPECIMEN) as image:
        covered = image.convert("RGB")
    covered.paste((128, 128, 128), (80, 45, 200, 240))
    covered.paste((128, 128, 128), (350, 45, 415, 100))
    content = encode(covered.rotate(angle, expand=True), "PNG")

    assert inspector.inspect(content).face_detected is False


@pytest.mark.parametrize(
    ("content", "sizes"),
    [
        pytest.param(
            SPECIMEN.read_bytes(),
            [(1000, 478), (478, 1000), (1000, 478), (478, 1000)],
            id="upright-face",
        ),
        pytest.param(
            plain(1000, 600), [(1000, 600), (600, 1000), (1000, 600), (600, 1000)], id="no-face"
        ),
    ],
)
def test_tries_the_four_orientations_even_after_finding_a_face(
    monkeypatch: pytest.MonkeyPatch, content: bytes, sizes: list[Size]
) -> None:
    """The first face found may be a blurry one seen upside down."""
    detector = cv2.FaceDetectorYN.create
    detected: list[Size] = []

    class Spy:
        def __init__(self, model: str, config: str, size: Size, min_score: float) -> None:
            self._detector = detector(model, config, size, min_score)

        def setInputSize(self, size: Size) -> None:  # noqa: N802 (OpenCV's name)
            self._detector.setInputSize(size)

        def detect(self, image: MatLike) -> tuple[int, MatLike]:
            height, width = image.shape[:2]
            detected.append((width, height))
            return self._detector.detect(image)

    monkeypatch.setattr(cv2, "FaceDetectorYN", SimpleNamespace(create=Spy))

    OpenCvImageInspector(min_sharpness=0).inspect(content)

    assert detected == sizes


# --- Sharpness of the text area, found from the face. ---

_Face = tuple[float, float, float, float]


class _FakeDetector:
    """Finds these faces in each orientation, numbered in the order the inspector tries them."""

    def __init__(self, faces: Mapping[int, Sequence[_Face]]) -> None:
        self._faces = faces
        self._calls = 0

    def setInputSize(self, size: Size) -> None:  # noqa: N802 (OpenCV's name)
        pass

    def detect(self, image: MatLike) -> tuple[int, MatLike | None]:
        faces = self._faces.get(self._calls)
        self._calls += 1
        return 1, None if faces is None else np.array(faces, np.float32)


def _inspect_with_faces(
    monkeypatch: pytest.MonkeyPatch, photo: Image.Image, faces: Mapping[int, Sequence[_Face]]
) -> ImageAnalysis:
    def create(*_: object) -> _FakeDetector:
        return _FakeDetector(faces)

    monkeypatch.setattr(cv2, "FaceDetectorYN", SimpleNamespace(create=create))
    return OpenCvImageInspector(min_sharpness=0).inspect(encode(photo, "PNG"))


def _laplacian_variance(photo: Image.Image, box: tuple[int, int, int, int]) -> float:
    return float(cv2.Laplacian(np.array(photo.crop(box).convert("L")), cv2.CV_64F).var())


def test_sharpness_is_measured_on_the_text_to_the_right_of_the_face(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    photo = noise(1000, 600)

    analysis = _inspect_with_faces(monkeypatch, photo, {0: [(100, 300, 100, 120)]})

    # The face is already 100 px wide, so nothing is resized.
    expected = _laplacian_variance(photo, (240, 264, 560, 480))
    assert analysis.sharpness == pytest.approx(expected)
    assert analysis.face_detected is True


@pytest.mark.parametrize(
    ("orientation", "turn"),
    [
        pytest.param(1, Image.Transpose.ROTATE_90, id="turned-left"),
        pytest.param(2, Image.Transpose.ROTATE_180, id="upside-down"),
        pytest.param(3, Image.Transpose.ROTATE_270, id="turned-right"),
    ],
)
def test_the_text_area_is_found_in_the_orientation_of_the_face(
    monkeypatch: pytest.MonkeyPatch, orientation: int, turn: Image.Transpose
) -> None:
    upright = noise(1000, 1000)

    analysis = _inspect_with_faces(
        monkeypatch, upright.transpose(turn), {orientation: [(100, 300, 100, 120)]}
    )

    expected = _laplacian_variance(upright, (240, 264, 560, 480))
    assert analysis.sharpness == pytest.approx(expected)


def test_the_text_area_is_taken_from_the_full_resolution_with_a_100_px_face(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The face is 75 px wide at 1000 px, so it is 300 px wide in this photo."""
    photo = noise(4000, 2400)

    analysis = _inspect_with_faces(monkeypatch, photo, {0: [(100, 300, 75, 90)]})

    # Shrinking averages the pixels. Skipping them would keep false detail.
    area = np.array(photo.crop((820, 1092, 1780, 1740)))
    shrunk = cv2.resize(area, (320, 216), interpolation=cv2.INTER_AREA)
    expected = float(cv2.Laplacian(shrunk, cv2.CV_64F).var())
    assert analysis.sharpness == pytest.approx(expected)


def test_a_small_text_area_is_enlarged_smoothly(monkeypatch: pytest.MonkeyPatch) -> None:
    photo = noise(1000, 600)

    analysis = _inspect_with_faces(monkeypatch, photo, {0: [(100, 300, 50, 60)]})

    # Repeating the pixels instead would add false edges.
    area = np.array(photo.crop((170, 282, 330, 390)))
    enlarged = cv2.resize(area, (320, 216), interpolation=cv2.INTER_LINEAR)
    expected = float(cv2.Laplacian(enlarged, cv2.CV_64F).var())
    assert analysis.sharpness == pytest.approx(expected)


def test_the_largest_face_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    """A DNI repeats its photo in a smaller size."""
    photo = noise(1000, 600)
    faces = [(700, 100, 40, 50), (100, 300, 100, 120), (600, 300, 50, 60)]

    analysis = _inspect_with_faces(monkeypatch, photo, {0: faces})

    expected = _laplacian_variance(photo, (240, 264, 560, 480))
    assert analysis.sharpness == pytest.approx(expected)


@pytest.mark.parametrize(
    ("face", "detected"),
    [
        pytest.param((603, 200, 100, 100), True, id="over-80-percent-of-the-width"),
        pytest.param((605, 200, 100, 100), False, id="under-80-percent-of-the-width"),
        pytest.param((100, -5, 100, 100), True, id="over-80-percent-below-the-top-edge"),
        pytest.param((100, -7, 100, 100), False, id="under-80-percent-below-the-top-edge"),
        pytest.param((100, 485, 100, 100), True, id="over-80-percent-above-the-bottom-edge"),
        pytest.param((100, 487, 100, 100), False, id="under-80-percent-above-the-bottom-edge"),
        pytest.param((900, 200, 100, 100), False, id="out-of-the-image"),
    ],
)
def test_a_face_without_its_text_area_does_not_count(
    monkeypatch: pytest.MonkeyPatch, face: _Face, detected: bool
) -> None:
    """Then the centre is measured, which a sharp background can raise. Without the points of
    the face, that measure can never lead to Verified."""
    photo = noise(1000, 600)

    analysis = _inspect_with_faces(monkeypatch, photo, {0: [face]})

    centre = _laplacian_variance(photo, (150, 90, 850, 510))
    assert analysis.face_detected is detected
    assert (analysis.sharpness == pytest.approx(centre)) is not detected


@pytest.mark.parametrize(
    ("upright", "upside_down"),
    [
        pytest.param((100, 300, 100, 120), (100, 300, 50, 60), id="blurry-first"),
        pytest.param((100, 300, 50, 60), (100, 300, 100, 120), id="blurry-last"),
    ],
)
def test_the_lowest_sharpness_of_the_orientations_is_used(
    monkeypatch: pytest.MonkeyPatch, upright: _Face, upside_down: _Face
) -> None:
    """YuNet can also find a blurry face upside down, with the background to its right."""
    photo = noise(1000, 600)
    alone = [
        _inspect_with_faces(monkeypatch, photo, {0: [upright]}).sharpness,
        _inspect_with_faces(monkeypatch, photo, {2: [upside_down]}).sharpness,
    ]

    both = _inspect_with_faces(monkeypatch, photo, {0: [upright], 2: [upside_down]})

    assert alone[0] != pytest.approx(alone[1], rel=0.1)
    assert both.sharpness == pytest.approx(min(alone))


@pytest.mark.parametrize("hidden", [0, 2])
def test_an_orientation_without_its_text_area_is_ignored(
    monkeypatch: pytest.MonkeyPatch, hidden: int
) -> None:
    photo = noise(1000, 600)
    visible = 2 - hidden
    expected = _inspect_with_faces(monkeypatch, photo, {visible: [(100, 300, 100, 120)]})

    both = _inspect_with_faces(
        monkeypatch, photo, {hidden: [(900, 200, 100, 100)], visible: [(100, 300, 100, 120)]}
    )

    assert expected.face_detected is True
    assert both == expected


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
@pytest.mark.parametrize("width", [300, 523])
def test_a_sharp_background_does_not_hide_a_blurry_document(width: int, angle: int) -> None:
    """The document only fills part of the centre, so measuring the centre would accept it."""
    sharp = _specimen_on_large_texture(width, angle, blur=0)
    blurry = _specimen_on_large_texture(width, angle, blur=3)
    inspector = OpenCvImageInspector(min_sharpness=190)

    assert inspector.inspect(sharp).face_detected is True
    with pytest.raises(BlurryImageError):
        inspector.inspect(blurry)


@pytest.mark.parametrize("scale", [1, 2, 4])
def test_the_decision_does_not_depend_on_the_resolution(scale: int) -> None:
    with Image.open(SPECIMEN) as image:
        sharp = image.convert("RGB")
    blurry = sharp.filter(ImageFilter.GaussianBlur(3))
    inspector = OpenCvImageInspector(min_sharpness=190)

    assert inspector.inspect(_enlarged(sharp, scale)).face_detected is True
    with pytest.raises(BlurryImageError):
        inspector.inspect(_enlarged(blurry, scale))


def test_a_document_cut_after_the_photo_has_no_face(inspector: ImageInspector) -> None:
    with Image.open(SPECIMEN) as image:
        cut = image.convert("RGB").crop((0, 0, 260, image.height))

    assert inspector.inspect(encode(cut, "PNG")).face_detected is False


def test_one_inspector_can_be_shared_between_threads(inspector: ImageInspector) -> None:
    """The detector keeps the input size as state, so concurrent calls could mix their images."""
    contents = [
        SPECIMEN.read_bytes(),
        plain(300, 300),
        _rotated_specimen(90),
        plain(300, 900),
    ] * 10

    with ThreadPoolExecutor(max_workers=8) as pool:
        faces = [analysis.face_detected for analysis in pool.map(inspector.inspect, contents)]

    assert faces == [True, False, True, False] * 10


def _rotated_specimen(angle: int) -> bytes:
    with Image.open(SPECIMEN) as image:
        return encode(image.convert("RGB").rotate(angle, expand=True), "PNG")


def _specimen_on_large_texture(width: int, angle: int, *, blur: int) -> bytes:
    with Image.open(SPECIMEN) as image:
        document = image.convert("RGB").filter(ImageFilter.GaussianBlur(blur))
    document = document.resize((width, round(width * document.height / document.width)))
    photo = noise(1000, 1000).convert("RGB")
    photo.paste(document, ((1000 - document.width) // 2, (1000 - document.height) // 2))
    return encode(photo.rotate(angle), "PNG")


def _enlarged(image: Image.Image, scale: int) -> bytes:
    size = (image.width * scale, image.height * scale)
    return encode(image.resize(size, Image.Resampling.BICUBIC), "PNG")
