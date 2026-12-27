from app.number_check import unsupported_numbers

ROWS = '["sale_price", "mrp"]\n[28619, 31799]\n["6500.00", null]\n["closes_at"]\n["21:00:00"]'


def test_supported_numbers_pass():
    assert unsupported_numbers("Rs 28,619, MRP Rs 31,799, or Rs 6,500. Closes 9 PM.", [ROWS]) == set()


def test_invented_numbers_are_found():
    assert unsupported_numbers("Rooms start at Rs 3,500.00.", [ROWS]) == {3500}


def test_customer_numbers_count_as_evidence():
    assert unsupported_numbers("Order 51790 is on its way.", [ROWS, "where is 51790"]) == set()


def test_paise_may_be_told_in_rupees():
    evidence = ['["TotalPaise"]\n["91200"]']
    assert unsupported_numbers("It is Rs 912.", evidence) == set()
    assert unsupported_numbers("It is Rs 912.", ['["Total"]\n["91200"]']) == {912}
