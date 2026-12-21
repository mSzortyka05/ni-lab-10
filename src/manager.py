"""
Manager class for handling apartment management operations.
"""

from typing import List
from datetime import datetime

from src.models import (
    Apartment,
    Bill,
    Parameters,
    Tenant,
    ApartmentEvent,
    TenantBlacklistEntry,
    TenantSettlement,
    Transfer,
    ApartmentSettlement,
)


class Manager:
    """
    Manager class responsible for loading data and providing methods
    to manage apartments, tenants, transfers, bills, and apartment events.

    Attributes
    ----------
    parameters : Parameters
        File paths and limits used to load and validate the data.
    apartments : dict[str, Apartment]
        Apartments indexed by their keys.
    tenants : dict[str, Tenant]
        Tenants indexed by their identifiers.
    transfers : list[Transfer]
        Tenant payments, deposits, and refunds.
    bills : list[Bill]
        Bills associated with apartments.
    tenants_blacklist : list[TenantBlacklistEntry]
        Tenants that are not eligible for rental.
    apartment_events : list[ApartmentEvent]
        Apartment events, populated by :meth:`load_additional_data`.

    Examples
    --------
    Run from the project root to load the default JSON files:

    >>> from src.manager import Manager
    >>> from src.models import Parameters
    >>> manager = Manager(Parameters())
    >>> manager.get_annual_balance(year=2025)
    6490.0
    """

    def __init__(self, parameters: Parameters):
        """Create a manager and load the primary data files.

        Args:
        ----
            parameters (Parameters): Paths and validation limits for the data.
        """
        self.parameters = parameters

        self.apartments = {}
        self.tenants = {}
        self.transfers = []
        self.bills = []
        self.tenants_blacklist = []
        self.apartment_events = []

        self.load_data()

    def load_data(self):
        """Load apartments, tenants, transfers, bills, and blacklist entries.

        Data is read from the JSON paths in :attr:`parameters`. This method
        replaces the corresponding in-memory collections.
        """
        self.apartments = Apartment.from_json_file(self.parameters.apartments_json_path)
        self.tenants = Tenant.from_json_file(self.parameters.tenants_json_path)
        self.transfers = Transfer.from_json_file(self.parameters.transfers_json_path)
        self.bills = Bill.from_json_file(self.parameters.bills_json_path)
        self.tenants_blacklist = TenantBlacklistEntry.from_json_file(
            self.parameters.tenants_blacklist_json_path
        )

    def load_additional_data(self):
        """Load apartment events from the configured JSON file.

        Replaces the current contents of :attr:`apartment_events`.
        """
        self.apartment_events = ApartmentEvent.from_json_file(
            self.parameters.apartment_events_json_path
        )

    def generate_apartment_events_report(
        self, apartment_key: str, only_unsolved: bool = True
    ) -> List[ApartmentEvent]:
        """Return apartment events matching an apartment and solved-state filter.

        Args:
        ----
            apartment_key (str): Key of the apartment to report on.
            only_unsolved (bool): If true, include only unresolved events.

        Returns:
        -------
            List[ApartmentEvent]: Matching apartment events.

        Raises:
        -------
            ValueError: If ``apartment_key`` is not present in the loaded data.

        Examples:
        --------
        Run from the project root so the default data paths resolve:

        >>> from src.manager import Manager
        >>> from src.models import Parameters
        >>> manager = Manager(Parameters())
        >>> manager.load_additional_data()
        >>> len(manager.generate_apartment_events_report("apart-polanka"))
        3
        """
        if apartment_key not in self.apartments:
            raise ValueError("Apartment key does not exist")
        return [
            event
            for event in self.apartment_events
            if event.apartment == apartment_key
            and (not event.solved or not only_unsolved)
        ]

    def check_tenants_apartment_keys(self) -> bool:
        """Check that every tenant refers to a loaded apartment.

        Returns:
        -------
            bool: ``True`` if all tenant apartment keys exist, otherwise ``False``.
        """
        for tenant in self.tenants.values():
            if tenant.apartment not in self.apartments:
                return False
        return True

    def get_apartment(self, apartment_key: str) -> Apartment | None:
        """Look up an apartment by key.

        Args:
        ----
            apartment_key (str): Key of the apartment to retrieve.

        Returns:
        -------
            Apartment | None: The matching apartment, or ``None`` if not found.
        """
        return self.apartments.get(apartment_key, None)

    def get_apartment_costs(
        self, apartment_key: str, year: int = None, month: int = None
    ) -> float | None:
        """Sum an apartment's bills, optionally filtered by year and month.

        Args:
        ----
            apartment_key (str): Key of the apartment whose costs are requested.
            year (int | None): Settlement year, or ``None`` to include all years.
            month (int | None): Settlement month, or ``None`` to include all months.

        Returns:
        -------
            float | None: Total bill amount, or ``None`` if the apartment is unknown.

        Raises:
        -------
            ValueError: If ``month`` is outside the range 1 through 12.

        Examples:
        --------
        Run from the project root so the default data paths resolve:

        >>> from src.manager import Manager
        >>> from src.models import Parameters
        >>> manager = Manager(Parameters())
        >>> manager.get_apartment_costs("apart-polanka", year=2025)
        1010.0
        """
        if month is not None and (month < 1 or month > 12):
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            return None
        total_cost = 0.0
        for bill in self.bills:
            if (
                bill.apartment == apartment_key
                and (year is None or bill.settlement_year == year)
                and (month is None or bill.settlement_month == month)
            ):
                total_cost += bill.amount_pln
        return total_cost

    def get_settlement(
        self, apartment_key: str, year: int, month: int
    ) -> ApartmentSettlement | None:
        """Build a monthly settlement from an apartment's bills.

        Args:
        ----
            apartment_key (str): Key of the apartment to settle.
            year (int): Settlement year.
            month (int): Settlement month, from 1 through 12.

        Returns:
        -------
            ApartmentSettlement | None: The settlement, or ``None`` if the
            apartment does not exist.

        Raises:
        -------
            ValueError: If ``month`` is outside the range 1 through 12.

        Examples:
        --------
        Run from the project root so the default data paths resolve:

        >>> from src.manager import Manager
        >>> from src.models import Parameters
        >>> manager = Manager(Parameters())
        >>> settlement = manager.get_settlement(
        ...     "apart-polanka", year=2025, month=1
        ... )
        >>> settlement.total_due_pln
        910.0
        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            return None
        total_cost = self.get_apartment_costs(apartment_key, year, month)
        if total_cost is None:
            return None

        return ApartmentSettlement(
            key=f"{apartment_key}-{year}-{month}",
            apartment=apartment_key,
            year=year,
            month=month,
            total_due_pln=total_cost,
        )

    def create_tenants_settlements(
        self, apartment_settlement: ApartmentSettlement
    ) -> List[TenantSettlement] | None:
        """Divide an apartment settlement equally among its tenants.

        Args:
        ----
            apartment_settlement (ApartmentSettlement): Settlement to allocate.

        Returns:
        -------
            List[TenantSettlement] | None: Tenant settlements, an empty list if
            there are no tenants, or ``None`` if the apartment is unknown.

        Raises:
        -------
            ValueError: If the settlement month is outside the range 1 through 12.
        """
        if apartment_settlement.month < 1 or apartment_settlement.month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_settlement.apartment not in self.apartments:
            return None
        tenants_in_apartment = [
            tenant
            for tenant in self.tenants.values()
            if tenant.apartment == apartment_settlement.apartment
        ]
        if not tenants_in_apartment:
            return []

        return [
            TenantSettlement(
                tenant=tenant.name,
                apartment_settlement=apartment_settlement.key,
                month=apartment_settlement.month,
                year=apartment_settlement.year,
                total_due_pln=apartment_settlement.total_due_pln
                / len(tenants_in_apartment),
            )
            for tenant in tenants_in_apartment
        ]

    def get_debtors(self, apartment_key: str, year: int, month: int) -> List[str]:
        """Find tenants whose payments are below their monthly settlement.

        Args:
        ----
            apartment_key (str): Key of the apartment to check.
            year (int): Settlement year.
            month (int): Settlement month, from 1 through 12.

        Returns:
        -------
            List[str]: Names of tenants who have not paid their full amount.

        Raises:
        -------
            ValueError: If ``month`` is outside the range 1 through 12.

        Examples:
        --------
        Run from the project root so the default data paths resolve:

        >>> from src.manager import Manager
        >>> from src.models import Parameters
        >>> manager = Manager(Parameters())
        >>> manager.get_debtors("apart-polanka", year=2025, month=2)
        ['Jan Nowak', 'Adam Kowalski', 'Ewa Adamska']
        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        output = []
        settlement = self.get_settlement(apartment_key, year, month)
        tenant_settlements = self.create_tenants_settlements(settlement)

        for tenant_settlement in tenant_settlements:
            tenant_transfers = [
                transfer
                for transfer in self.transfers
                if self.tenants[transfer.tenant].name == tenant_settlement.tenant
                and transfer.settlement_year == year
                and transfer.settlement_month == month
            ]
            total_paid = sum(
                transfer.amount_pln
                for transfer in tenant_transfers
                if transfer.settlement_year == year
                and transfer.settlement_month == month
            )
            if total_paid < tenant_settlement.total_due_pln:
                output.append(tenant_settlement.tenant)
        return output

    def calculate_tax(self, year: int, month: int, tax_rate: float) -> float:
        """Calculate tax on transfers recorded for one settlement month.

        Args:
        ----
            year (int): Settlement year.
            month (int): Settlement month.
            tax_rate (float): Rate multiplied by the total transfer income.

        Returns:
        -------
            float: Tax amount rounded to the nearest whole PLN.

        Examples:
        --------
        Run from the project root so the default data paths resolve:

        >>> from src.manager import Manager
        >>> from src.models import Parameters
        >>> manager = Manager(Parameters())
        >>> manager.calculate_tax(year=2025, month=1, tax_rate=0.19)
        1425.0
        """
        total_income = sum(
            transfer.amount_pln
            for transfer in self.transfers
            if transfer.settlement_year == year and transfer.settlement_month == month
        )
        return round(total_income * tax_rate, 0)

    def check_deposits(self) -> float:
        """Compare recorded tenant deposits with required deposits.

        Returns:
        -------
            float: Recorded deposits minus required tenant deposits. A negative
            value means the recorded amount is insufficient.
        """
        total_deposits = 0.0
        total_due = 0.0
        for _, tenant in self.tenants.items():
            total_deposits += sum(
                transfer.amount_pln
                for transfer in self.transfers
                if self.tenants[transfer.tenant].name == tenant.name
                and transfer.type == "deposit"
            )
            total_due += tenant.deposit_pln

        return total_deposits - total_due

    def get_annual_balance(self, year: int) -> float:
        """Calculate annual transfer income minus bills.

        Args:
        ----
            year (int): The year for which to calculate the balance.

        Returns:
        -------
            float: The annual balance in PLN; negative values indicate that bills
            exceeded income.

        Examples:
        --------
        Create a manager with the default data files, then calculate the balance:

        >>> from src.manager import Manager
        >>> from src.models import Parameters
        >>> manager = Manager(Parameters())
        >>> manager.get_annual_balance(year=2025)
        6490.0
        """
        total_income = sum(
            transfer.amount_pln
            for transfer in self.transfers
            if transfer.settlement_year == year
        )
        total_due = sum(
            bill.amount_pln for bill in self.bills if bill.settlement_year == year
        )
        return total_income - total_due

    def has_any_bills(self, apartment_key: str, year: int, month: int) -> bool:
        """Check whether an apartment has bills for a settlement month.

        Args:
        ----
            apartment_key (str): Key of the apartment to check.
            year (int): Settlement year.
            month (int): Settlement month, from 1 through 12.

        Returns:
        -------
            bool: ``True`` if at least one matching bill exists.

        Raises:
        -------
            ValueError: If ``month`` is invalid or ``apartment_key`` is unknown.
        """
        if month < 1 or month > 12:
            raise ValueError("Month must be between 1 and 12")
        if apartment_key not in self.apartments:
            raise ValueError("Apartment key does not exist")
        return any(
            bill
            for bill in self.bills
            if bill.apartment == apartment_key
            and bill.settlement_year == year
            and bill.settlement_month == month
        )

    def check_transfers_amount_range(self) -> bool:
        """Check that transfer and refund amounts respect configured limits.

        Returns:
        -------
            bool: ``True`` if every amount is within the configured range.
        """
        for transfer in self.transfers:
            if (
                transfer.amount_pln > self.parameters.max_transfer_pln
                or transfer.amount_pln < -self.parameters.max_refund_pln
            ):
                return False
        return True

    def check_tenant_blacklist(self, tenant_name: str) -> bool:
        """Check whether a tenant appears in the blacklist.

        Args:
        ----
            tenant_name (str): Name of the tenant to look up.

        Returns:
        -------
            bool: ``True`` if a matching blacklist entry exists.
        """
        return any(
            entry for entry in self.tenants_blacklist if entry.tenant == tenant_name
        )

    def check_transfers_tenant(self) -> bool:
        """Validate transfer tenant references and agreement years.

        Returns:
        -------
            bool: ``True`` if every transfer references a tenant and its settlement
            year is within that tenant's agreement years.
        """
        for transfer in self.transfers:
            if transfer.tenant not in self.tenants:
                return False
            if (
                transfer.settlement_year is not None
                and transfer.settlement_month is not None
            ):
                agreement_from = self.tenants[transfer.tenant].date_agreement_from
                agreement_from = datetime.strptime(agreement_from, "%Y-%m-%d").date()
                agreement_to = self.tenants[transfer.tenant].date_agreement_to
                agreement_to = datetime.strptime(agreement_to, "%Y-%m-%d").date()
                if (transfer.settlement_year < agreement_from.year) or (
                    transfer.settlement_year > agreement_to.year
                ):
                    return False

        return True
