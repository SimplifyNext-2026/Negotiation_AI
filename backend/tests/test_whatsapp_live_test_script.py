import csv

from scripts import prepare_whatsapp_live_test


def test_preparer_uses_environment_recipient_without_printing_it(
    monkeypatch, tmp_path, capsys
) -> None:
    output = tmp_path / "whatsapp_live_test.csv"
    recipient = "+6512345678"
    monkeypatch.setenv("WHATSAPP_LIVE_TEST_LISTING_ID", "CSV_001")
    monkeypatch.setenv("WHATSAPP_LIVE_TEST_RECIPIENT", recipient)
    monkeypatch.setattr(prepare_whatsapp_live_test, "OUTPUT_CSV", output)

    prepare_whatsapp_live_test.main()

    with output.open(encoding="utf-8", newline="") as generated:
        row = next(csv.DictReader(generated))
    captured = capsys.readouterr()
    assert row["listing_id"] == "CSV_001"
    assert row["contact_phone"] == recipient
    assert row["contact_authorization_reference"] == (
        "self-consent-whatsapp-live-validation"
    )
    assert row["data_received_at"]
    assert recipient not in captured.out
    assert recipient not in captured.err


def test_preparer_falls_back_to_project_env_without_printing_values(
    monkeypatch, tmp_path, capsys
) -> None:
    recipient = "+65" + "12345678"
    output = tmp_path / "whatsapp_live_test.csv"
    (tmp_path / ".env").write_text(
        "WHATSAPP_LIVE_TEST_LISTING_ID=CSV_001\n"
        f"WHATSAPP_LIVE_TEST_RECIPIENT={recipient}\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("WHATSAPP_LIVE_TEST_LISTING_ID", raising=False)
    monkeypatch.delenv("WHATSAPP_LIVE_TEST_RECIPIENT", raising=False)
    monkeypatch.setattr(prepare_whatsapp_live_test, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(prepare_whatsapp_live_test, "OUTPUT_CSV", output)

    prepare_whatsapp_live_test.main()

    with output.open(encoding="utf-8", newline="") as generated:
        row = next(csv.DictReader(generated))
    captured = capsys.readouterr()
    assert row["contact_phone"] == recipient
    assert recipient not in captured.out
    assert recipient not in captured.err
