"""Seed the database with two demo tenants and sample CRM data.

Run with:  python3 -m saas_crm.seed
"""
from __future__ import annotations

from . import repository as repo
from .db import init_db, reset_db


def seed_tenant(name: str, slug: str, plan: str, owner_name: str,
                owner_email: str, password: str) -> int:
    tenant_id = repo.create_tenant(name, slug, plan)
    user_id = repo.create_user(tenant_id, owner_email, password, owner_name, "owner")

    acme = repo.create_company(tenant_id, "Globex Corporation", "globex.com", "Manufacturing")
    initech = repo.create_company(tenant_id, "Initech", "initech.io", "Software")
    umbrella = repo.create_company(tenant_id, "Umbrella Health", "umbrella.health", "Healthcare")

    c1 = repo.create_contact(tenant_id, "Ada", "Lovelace", "ada@globex.com",
                             "+1 555 0100", "CTO", "customer", acme)
    c2 = repo.create_contact(tenant_id, "Alan", "Turing", "alan@initech.io",
                             "+1 555 0111", "VP Engineering", "prospect", initech)
    c3 = repo.create_contact(tenant_id, "Grace", "Hopper", "grace@umbrella.health",
                             "+1 555 0122", "Director", "lead", umbrella)

    repo.create_deal(tenant_id, "Globex platform renewal", 48000, "negotiation",
                     contact_id=c1, company_id=acme, expected_close="2025-03-15")
    repo.create_deal(tenant_id, "Initech pilot expansion", 22000, "proposal",
                     contact_id=c2, company_id=initech, expected_close="2025-04-01")
    repo.create_deal(tenant_id, "Umbrella onboarding", 9500, "qualified",
                     contact_id=c3, company_id=umbrella, expected_close="2025-04-20")
    repo.create_deal(tenant_id, "Globex add-on seats", 12000, "won",
                     contact_id=c1, company_id=acme)

    repo.create_task(tenant_id, "Send renewal proposal", "2025-03-10", "high")
    repo.create_task(tenant_id, "Schedule Initech demo", "2025-03-12", "medium")
    repo.create_task(tenant_id, "Follow up with Grace", "2025-03-14", "low")

    repo.log_activity(tenant_id, user_id, "seeded demo data", detail=name)
    return tenant_id


def main() -> None:
    reset_db()
    init_db()
    seed_tenant("Acme Inc.", "acme", "pro", "Jane Doe", "jane@acme.com", "password123")
    seed_tenant("Beta Labs", "beta", "trial", "John Smith", "john@beta.com", "password123")
    print("Seeded 2 tenants:")
    print("  acme / jane@acme.com / password123")
    print("  beta / john@beta.com / password123")


if __name__ == "__main__":
    main()
