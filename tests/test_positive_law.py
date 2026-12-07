"""A title's positive-law flag, read from the `<meta>` of a title zip."""

import zipfile

from ingest.positive_law import read_flag

NS1 = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"'
NS2 = 'xmlns="http://schemas.gpo.gov/xml/uslm"'


def _title(ns: str, number: str, property_line: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<uscDoc {ns} xmlns:dc="http://purl.org/dc/elements/1.1/" identifier="/us/usc/t{number}">\n'
        "<meta>\n"
        f"  <dc:title>Title {number}</dc:title>\n"
        f"  <docNumber>{number}</docNumber>\n"
        f"  <docPublicationName>Online@119-149</docPublicationName>\n"
        f"  {property_line}\n"
        "</meta>\n"
        f'<main><title identifier="/us/usc/t{number}"><num value="{number}">Title {number}—</num>'
        "<heading>GENERAL PROVISIONS</heading>"
        # Long enough that the read stops at the end of <meta>, not of the file.
        + "<note><p>"
        + "x" * 400_000
        + "</p></note>"
        "</title></main></uscDoc>\n"
    )


def _zip(tmp_path, name: str, xml: str):
    path = tmp_path / f"xml_{name}@119-149.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{name}.xml", xml)
    return path


def test_a_positive_law_title_reads_true(tmp_path):
    xml = _title(NS1, "1", '<property role="is-positive-law">yes</property>')
    assert read_flag(_zip(tmp_path, "usc01", xml)) is True


def test_a_title_not_enacted_reads_false(tmp_path):
    xml = _title(NS1, "16", '<property role="is-positive-law">no</property>')
    assert read_flag(_zip(tmp_path, "usc16", xml)) is False


def test_a_file_with_no_flag_reads_none(tmp_path):
    xml = _title(NS2, "1", "<dc:publisher>OLRC</dc:publisher>")
    assert read_flag(_zip(tmp_path, "usc01", xml)) is None
