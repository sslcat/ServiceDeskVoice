"""Invented tickets, knowledge and employees. No customer records or external calls."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Operator:
    tenant: str
    agent: str


PROFILES = {
    "fern": Operator("north", "fern"),
    "jules": Operator("north", "jules"),
    "kel": Operator("west", "kel"),
}

# Team-local identifiers intentionally collide across tenants.
TICKETS = [
    ("north", "T-10", "fern", "E-17", "Missing headset", "Headset replacement for a new laptop"),
    ("north", "T-11", "fern", "E-21", "Travel claim", "Expense report receipt upload failed"),
    ("north", "T-12", "jules", "E-44", "Display issue", "External display replacement"),
    ("north", "T-13", "fern", "E-91", "Question", "Could somebody help me with the thing?"),
    ("north", "T-14", "fern", "E-17", "Software request", "Design software license request"),
    ("west", "T-10", "kel", "E-17", "Travel expense", "Travel reimbursement deadline"),
]

DEVICES = [
    ("north", "E-17", "L-72", "Notebook"),
    ("north", "E-21", "D-10", "Desktop"),
    ("north", "E-44", "D-11", "Desktop"),
    ("west", "E-17", "L-10", "Notebook"),
]

# A published article authorizes a recommendation, never the account-changing action.
ARTICLES = [
    ("north", "K-01", "Headset replacement", "Request a replacement headset through equipment support.", "equipment"),
    ("north", "K-02", "Expense report receipt", "Upload the receipt again in the travel expense report.", "finance"),
    ("north", "K-03", "Design software license", "Route the software license request to the application owner.", "applications"),
    ("north", "K-04", "External display", "Contact equipment support for a faulty external display.", "equipment"),
    ("west", "K-02", "Travel reimbursement deadline", "Ask the travel desk about a reimbursement deadline.", "travel"),
    ("west", "K-11", "Headset repair", "Contact the regional equipment queue for a repair.", "regional"),
]
