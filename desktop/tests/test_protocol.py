import random

import pytest

from desktop.communication import protocol as P


@pytest.mark.parametrize("data", [b"", b"\x00", b"\x00\x00", b"abc", b"a\x00b", bytes(range(256)),
                                  b"\x01" * 254, b"\x01" * 255, b"\x01" * 253 + b"\x00", bytes(1000)])
def test_cobs_roundtrip(data):
    enc = P.cobs_encode(data)
    assert b"\x00" not in enc
    assert P.cobs_decode(enc) == data


def test_cobs_random():
    rng = random.Random(7)
    for _ in range(500):
        data = bytes(rng.choice([0, 1, 255, rng.randrange(256)]) for _ in range(rng.randrange(0, 700)))
        assert P.cobs_decode(P.cobs_encode(data)) == data


def test_crc16_known_vector():
    # CRC-16/CCITT-FALSE("123456789") = 0x29B1
    assert P.crc16_ccitt(b"123456789") == 0x29B1


def test_frame_roundtrip_and_stream_resync():
    frames = [P.encode_json({"type": "ping", "n": i}) for i in range(5)]
    # mensagens de boot da ROM, lixo colado no quadro 2 e quadro 3 truncado
    noise = b"\xff\x13garbage\x00\x00ets Jun  8 2016 00:22:57\r\n\x00"
    stream = noise + b"".join(frames[:2]) + b"\x42\x43" + frames[2] + frames[3][:5] + b"\x00" + frames[4]
    dec = P.FrameDecoder()
    got = [f.json()["n"] for f in dec.feed(stream)]
    assert got == [0, 1, 4]
    assert dec.crc_errors + dec.format_errors >= 3


def test_frame_split_byte_by_byte():
    fr = P.encode_json({"type": "media", "title": "Coração Acelerado — ação"})
    dec = P.FrameDecoder()
    out = []
    for b in fr:
        out += list(dec.feed(bytes([b])))
    assert len(out) == 1 and out[0].json()["title"] == "Coração Acelerado — ação"


def test_corrupted_frame_is_rejected():
    fr = bytearray(P.encode_json({"type": "ping", "n": 1}))
    fr[3] ^= 0x20
    dec = P.FrameDecoder()
    assert list(dec.feed(bytes(fr))) == []
    assert dec.crc_errors == 1


def test_payload_limit():
    with pytest.raises(ValueError):
        P.encode_frame(P.T_JSON, b"x" * (P.MAX_PAYLOAD + 1))
    dec = P.FrameDecoder()
    big = P.cobs_encode(b"\x10" + b"x" * (P.MAX_PAYLOAD + 100) + b"\x00\x00") + b"\x00"
    ok = P.encode_json({"type": "ping", "n": 9})
    got = list(dec.feed(big + ok))
    assert [f.json()["n"] for f in got] == [9]
    assert dec.overflow_errors == 1


def test_img_messages():
    data = bytes(range(200)) * 10
    begin = list(P.FrameDecoder().feed(P.encode_img_begin(0xAABBCCDD, data, 140, 140)))[0]
    assert begin.type == P.T_IMG_BEGIN
    assert P.decode_img_begin(begin.payload) == (0xAABBCCDD, len(data), P.crc32(data), 140, 140, 1)
    ch = list(P.FrameDecoder().feed(P.encode_img_chunk(5, 1024, data[:100])))[0]
    assert P.decode_img_chunk(ch.payload) == (5, 1024, data[:100])
    ack = list(P.FrameDecoder().feed(P.encode_img_ack(5, P.IMG_GAP, 2048)))[0]
    assert P.decode_img_ack(ack.payload) == (5, P.IMG_GAP, 2048)
