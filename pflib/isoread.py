"""pflib.isoread - small read helpers for a PSP disc image (ISO9660 via pycdlib): PARAM.SFO,
file bytes and directory listings. Read only."""
import io
import struct


def parse_sfo(data):
    """PARAM.SFO -> {key: str|int}. Raises ValueError on a bad header."""
    if len(data) < 20 or data[:4] != b"\0PSF":
        raise ValueError("not a PARAM.SFO")
    _magic, _ver, key_start, data_start, count = struct.unpack_from("<5I", data)
    out = {}
    for i in range(count):
        ko, fmt, length, _cap, off = struct.unpack_from("<HHIII", data, 20 + 16 * i)
        end = data.index(b"\0", key_start + ko)
        key = data[key_start + ko:end].decode("ascii", "replace")
        raw = data[data_start + off:data_start + off + length]
        if fmt == 0x0404 and length >= 4:
            out[key] = struct.unpack_from("<I", raw)[0]
        else:
            out[key] = raw.split(b"\0", 1)[0].decode("utf-8", "replace")
    return out


def _read(iso, path, limit=64 << 20):
    rec = iso.get_record(iso_path=path)
    if rec.data_length > limit:
        raise ValueError(f"{path} too large to inspect")
    buf = io.BytesIO()
    iso.get_file_from_iso_fp(buf, iso_path=path)
    return buf.getvalue()


def _children(iso, dirpath):
    """{NAME without ;version (upper): identifier as recorded} for files in dirpath."""
    names = {}
    for child in iso.list_children(iso_path=dirpath):
        if child is None or child.is_dot() or child.is_dotdot() or child.is_dir():
            continue
        ident = child.file_identifier().decode("ascii", "replace")
        names[ident.split(";")[0].upper()] = ident
    return names
