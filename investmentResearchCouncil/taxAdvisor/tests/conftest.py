from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from investment_tax_advisor.schemas import IncomeDetails, TaxCalculationRequest, TaxpayerProfile


@pytest.fixture
def request_factory():
    def factory(
        *,
        gross_salary: str = "0",
        basic_salary: str = "0",
        employer_nps: str = "0",
    ) -> TaxCalculationRequest:
        return TaxCalculationRequest(
            taxpayer=TaxpayerProfile(
                date_of_birth=date(1990, 1, 1),
                residential_status="resident",
            ),
            income=IncomeDetails(
                gross_salary=Decimal(gross_salary),
                basic_salary=Decimal(basic_salary),
                employer_nps_contribution=Decimal(employer_nps),
            ),
        )

    return factory
