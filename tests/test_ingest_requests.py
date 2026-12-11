"""csv, slack, eml; e-mail greeting and signature removed; area only from the registry; anchor date."""
import datetime as dt
from pathlib import Path

from receipt_agent.cleaning.requests import FLAG_DECLARED_AREA_DIFFERS, FLAG_UNKNOWN_REQUESTER, clean_request
from receipt_agent.ingest.requests import read_all_requests

FIX = Path(__file__).parent / "fixtures"


def _requests(registry):
    raws = read_all_requests(FIX)
    return raws, {r.request_id: clean_request(r, registry) for r in raws}


def test_reads_the_three_channels(registry):
    raws, _ = _requests(registry)
    assert [(r.channel, r.request_id) for r in raws] == [
        ("csv", "PED-T001"), ("csv", "PED-T004"), ("slack", "PED-T002"), ("slack", "PED-T005"), ("email", "PED-T003")]
    email = raws[-1]
    assert (email.sender_email, email.declared_area) == ("carla.teste@exemplo.example", "RH")


def test_text_is_cleaned_and_email_signature_removed(registry):
    _, reqs = _requests(registry)
    assert reqs["PED-T001"].text.startswith("Bom dia! Podem me enviar")  # double space collapsed
    assert reqs["PED-T003"].text == "Podem enviar o comprovante da folha de outubro?"


def test_requester_and_area_come_from_the_registry_only(registry):
    _, reqs = _requests(registry)
    assert reqs["PED-T001"].requester.area == "Marketing" and not reqs["PED-T001"].flags
    assert reqs["PED-T002"].requester.name == "Bruno Teste"  # by Slack id
    assert reqs["PED-T003"].requester.area == "RH"
    # declares Marketing in the CSV and in the text, registry says Jurídico: area stays Jurídico
    assert reqs["PED-T004"].requester.area == "Jurídico"
    assert reqs["PED-T004"].flags == {FLAG_DECLARED_AREA_DIFFERS}
    assert reqs["PED-T005"].requester is None and reqs["PED-T005"].flags == {FLAG_UNKNOWN_REQUESTER}


def test_anchor_date_per_channel(registry):
    _, reqs = _requests(registry)
    assert reqs["PED-T001"].sent_on == dt.date(2026, 11, 24)
    assert reqs["PED-T003"].sent_on == dt.date(2026, 11, 9)  # 23:56 -0300 stays on the 9th
    assert reqs["PED-T005"].sent_on == dt.date(2026, 11, 16)  # 01:30 UTC on the 17th is 22:30 local on the 16th
