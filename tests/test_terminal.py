import pytest

from wane.terminal import _scale_hex, decode_keys, parse_background_reply


@pytest.mark.parametrize(
    ("data", "keys"),
    [
        (b"", []),
        (b"q", ["q"]),
        (b" r+", [" ", "r", "+"]),
        (b"\x1b", ["esc"]),  # a lone escape is a keypress
        (b"\x1b[A", []),  # arrow keys are swallowed
        (b"\x1b[A\x1b[Bq", ["q"]),
        (b"\x1b[1;5Dq", ["q"]),  # parameterised sequences are consumed whole
        (b"\x1bOP", []),  # function keys
        (b"\x1ba", []),  # alt-modified keys bind to nothing
        (b"\x1b]11;rgb:1e1e/1e1e/2e2e\x07d", ["d"]),  # a late terminal reply
        (b"\x03", ["\x03"]),
        (b"\xc3\xa9", ["é"]),
    ],
)
def test_decoding_keys(data, keys):
    assert decode_keys(data) == keys


def test_a_truncated_arrow_does_not_hang_or_leak():
    assert decode_keys(b"\x1b[") == []


def test_invalid_bytes_do_not_raise():
    assert decode_keys(b"\xff\xfe") == ["�", "�"]


@pytest.mark.parametrize(
    ("component", "value"),
    [(b"0", 0), (b"f", 255), (b"ff", 255), (b"80", 128), (b"ffff", 255), (b"8080", 128)],
)
def test_hex_components_scale_to_bytes(component, value):
    assert _scale_hex(component) == value


def test_parsing_a_background_reply():
    assert parse_background_reply(b"\x1b]11;rgb:0000/0000/0000\x07") == (0, 0, 0)
    assert parse_background_reply(b"junk\x1b]11;rgb:ffff/8080/0000\x1b\\") == (255, 128, 0)


def test_a_silent_terminal_yields_nothing():
    assert parse_background_reply(b"") is None
    assert parse_background_reply(b"\x1b]11;not-a-colour\x07") is None
