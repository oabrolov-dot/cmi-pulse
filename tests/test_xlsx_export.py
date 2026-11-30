import openpyxl
from app.etl.seed_data import seed_all
from app.services.export_xlsx import generate_xlsx


def test_xlsx_export_structure_and_withheld():
    seed_all()
    path = generate_xlsx(page="mineral", lang="ru", mineral_id="li", stage="mining")
    assert path.exists()

    wb = openpyxl.load_workbook(str(path))
    assert wb.sheetnames == ["Data", "Metadata", "Sources", "Notes"]

    ws_data = wb["Data"]
    headers = [c.value for c in ws_data[1]]
    assert headers[0] == "country_iso3"
    assert "status" in headers

    # Проверяем, что для США (Withheld) status == 'W', а value пустое (None)
    found_us_w = False
    for row in ws_data.iter_rows(min_row=2, values_only=True):
        if row[0] == "USA" and row[7] == "W":
            found_us_w = True
            assert row[5] is None
        elif row[7] == "ok":
            assert isinstance(row[5], (int, float))
    assert found_us_w
